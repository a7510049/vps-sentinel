#!/usr/bin/env bash
# 哨站：雲端硬碟（FileBrowser Quantum）
#
# 用法：
#   sudo bash cloud.sh 50          安裝雲端硬碟，最多可以放 50 GB（之後再執行一次就能改大小）
#   sudo bash cloud.sh 檢查         連不上時用這個找原因
#   sudo bash cloud.sh 整理         補足容量、修好刪不掉的檔案、把刪掉的檔案佔的主機空間還回去（更新哨兵時會自動做）
#   sudo bash cloud.sh 更新         更新到官方最新版（檔案和帳號都保留，哨兵網頁上也能按）
#   sudo bash cloud.sh 移除         移除雲端硬碟程式（檔案會保留）
#
# 做了什麼：
#   1. 建一個固定大小的「空間檔」掛在 /srv/cloud，放滿就是滿了，不會吃掉整台主機的硬碟
#   2. 用 Docker 跑 FileBrowser Quantum（網頁版檔案總管），只看得到 /srv/cloud
#   3. 有網域：接在哨兵的網址後面 https://你的網域/cloud/ ，不用另外開連接埠
#      沒網域：一樣接在哨兵的網址後面 http://IP:8787/cloud/ （由哨兵轉送，也不用另外開連接埠）
#   4. 哨兵的磁碟卡片會出現雲端硬碟的入口和用量
#   5. 不用另外的帳號密碼：已經登入哨兵，點「☁ 雲端」就直接進去（由哨兵替你登入）
#   6. 空間檔整顆加密（LUKS2，AES-256-XTS）：鑰匙是 /etc/vps-cloud.key（只有 root 讀得到，跟著每日備份），
#      空間檔被複製走只是亂碼；雲端硬碟程式看到的還是一般資料夾，更新不受影響
#   7. 主機沒有 ffmpeg 就裝（相簿的影片要用；安裝、更新時都會檢查）
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "請用 sudo 執行：sudo bash cloud.sh 50"; exit 1; }

CONF=/etc/vps-sentinel-lite.conf
BASE=/var/lib/vps-cloud
IMG=$BASE/disk.img
MNT=/srv/cloud
APP=/opt/vps-cloud
NAME=vps-cloud
IMAGE=ghcr.io/gtsteffaniak/filebrowser:stable
LOCAL_PORT=8099          # 只給本機的 Caddy 連
MOUNT_UNIT=/etc/systemd/system/srv-cloud.mount
KEY=/etc/vps-cloud.key   # 加密鑰匙（不見了檔案就打不開：每日備份裡有）
MAP=vps-cloud            # 解鎖後的磁碟：/dev/mapper/vps-cloud
UNLOCK_UNIT=/etc/systemd/system/vps-cloud-unlock.service

[ -f "$CONF" ] || { echo "❌ 請先安裝哨站（bash install.sh）"; exit 1; }
set_conf() {
  python3 - "$CONF" "$1" "$2" <<'PY'
import os, re, sys
p, k, v = sys.argv[1:4]
v = re.sub(r"[\r\n]", "", v)
try:
    with open(p, encoding="utf-8") as f:
        txt = f.read()
except OSError:
    txt = ""
line = f"{k}={v}"
if re.search(rf"(?m)^{re.escape(k)}=.*$", txt):
    txt = re.sub(rf"(?m)^{re.escape(k)}=.*$", lambda _: line, txt, count=1)
else:
    txt = txt.rstrip("\n") + "\n" + line + "\n"
tmp = p + ".tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(txt)
os.chmod(tmp, 0o600)
os.replace(tmp, p)
PY
}
get_conf() { grep -E "^$1=" "$CONF" | head -1 | cut -d= -f2- || true; }

# ── 相簿轉影片用的 ffmpeg ──
# 主機沒有才裝（雲端硬碟容器裡的 ffmpeg 只有硬體轉檔，VPS 用不了，影片會轉不出來）；裝不起來不影響雲端硬碟
FF_NEW=0
need_ff() {
  command -v ffmpeg >/dev/null && return 0
  echo "▶ 安裝轉檔程式（ffmpeg，相簿的影片要用）…"
  if { DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ffmpeg; } >/dev/null 2>&1 \
     && command -v ffmpeg >/dev/null; then
    FF_NEW=1
  else
    echo "   ⚠️ 轉檔程式（ffmpeg）沒裝成，相簿的影片會轉不出來"
  fi
  return 0
}

# ── 整顆加密 ──
is_enc() { command -v cryptsetup >/dev/null && [ -f "$IMG" ] && cryptsetup isLuks "$IMG" 2>/dev/null; }
need_crypt() {
  command -v cryptsetup >/dev/null && return 0
  echo "▶ 安裝加密工具…"
  { apt-get update -qq && apt-get install -y -qq cryptsetup-bin; } >/dev/null 2>&1 || { echo "❌ 加密工具（cryptsetup）安裝失敗"; return 1; }
}
make_key() {
  [ -s "$KEY" ] && return 0
  ( umask 077; head -c 64 /dev/urandom > "$KEY.tmp" ) && chmod 400 "$KEY.tmp" && mv "$KEY.tmp" "$KEY"
}
luks_new() {   # luks_new 空間檔 名稱：格式化成加密的、解鎖、做好 ext4
  cryptsetup luksFormat --batch-mode --type luks2 --cipher aes-xts-plain64 --key-size 512 --hash sha512 \
    --pbkdf argon2id --key-file "$KEY" "$1" >/dev/null &&
  cryptsetup open --type luks2 --allow-discards --key-file "$KEY" "$1" "$2" &&
  mkfs.ext4 -q -F -m 0 -L vps-cloud "/dev/mapper/$2"
}
luks_grow() {  # 空間檔變大之後：解鎖的磁碟跟著變大
  local loop; loop="$(cryptsetup status "$MAP" 2>/dev/null | awk '$1=="device:"{print $2}')"
  [ -n "$loop" ] && losetup -c "$loop" 2>/dev/null
  cryptsetup resize --key-file "$KEY" "$MAP"
}
write_units() {   # 開機時先解鎖、再掛上（nofail 不能拿掉：沒有它，掛載要排在「本機磁碟都好了」前面、解鎖又要排在後面，
                  # 兩個互相等，系統每次開機會隨便取消一個，雲端硬碟就有時候沒掛上）
    cat > "$UNLOCK_UNIT" <<EOF
[Unit]
Description=哨站雲端硬碟解鎖
After=local-fs.target
Before=srv-cloud.mount

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'cryptsetup status $MAP >/dev/null 2>&1 || cryptsetup open --type luks2 --allow-discards --key-file $KEY $IMG $MAP'
ExecStop=-/bin/sh -c 'cryptsetup close $MAP'

[Install]
WantedBy=multi-user.target
EOF
    cat > "$MOUNT_UNIT" <<EOF
[Unit]
Description=哨站雲端硬碟空間
Requires=vps-cloud-unlock.service
After=vps-cloud-unlock.service

[Mount]
What=/dev/mapper/$MAP
Where=$MNT
Type=ext4
Options=noatime,discard,nofail

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable vps-cloud-unlock.service >/dev/null 2>&1 || true
}

# 舊的開機設定會「互相等」：換成新的（下次開機生效，不用重掛）
fix_units() {
  [ -f "$MOUNT_UNIT" ] && ! grep -q nofail "$MOUNT_UNIT" && write_units
  return 0
}

# 動到空間的時候拿著這把鎖：哨兵每分鐘會自己把掉了的雲端硬碟掛回去，這時不能讓它插手（檔案系統會壞）
hold_lock() {
  exec 9>/run/vps-cloud.lock
  flock -w 180 9 || { echo "❌ 雲端硬碟正在恢復或更新，等一下再試"; exit 1; }
}

run_container() {
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  docker run -d --name "$NAME" --restart unless-stopped \
    -p "127.0.0.1:$LOCAL_PORT:80" \
    -v "$MNT":/folder \
    -v "$APP/data":/home/filebrowser/data \
    -e FILEBROWSER_CONFIG=/home/filebrowser/data/config.yaml \
    "${1:-$IMAGE}" >/dev/null
}

# 等雲端硬碟真的能連上（最多 60 秒）；連不上就把原因印出來
wait_ready() {
  local port="$LOCAL_PORT"
  for _ in $(seq 1 30); do
    curl -fsS -o /dev/null --max-time 2 "http://127.0.0.1:$port/cloud/health" && return 0
    sleep 2
  done
  echo "❌ 雲端硬碟程式啟動失敗，下面是它最後的訊息（請截圖給我）："
  docker ps -a --filter "name=^$NAME\$" --format '   狀態：{{.Status}}'
  docker logs --tail 25 "$NAME" 2>&1 | sed 's/^/   /'
  return 1
}

# 讓雲端硬碟「真正能放的空間」等於設定的大小。
# 格式化本身會佔掉大約 2%（檔案目錄表、日誌），所以設 30 GB 只剩 29.多；這裡把空間檔加大補回來。
# 空間檔是「用多少佔多少」，加大不會多吃主機硬碟。掛著也能直接加大，不用停雲端硬碟。
top_up() {
  local want=$(( $1 * 1073741824 )) have dev fs size
  mountpoint -q "$MNT" || return 0
  dev="$(findmnt -no SOURCE "$MNT")"
  for _ in 1 2 3; do
    have=$(df -B1 --output=size "$MNT" | tail -1 | tr -d ' ')
    [ $(( want - have )) -lt 4194304 ] && return 0          # 差不到 4 MB 就算剛好
    fs=$(dumpe2fs -h "$dev" 2>/dev/null | awk -F: '/^Block count/{c=$2} /^Block size/{s=$2} END{print c*s}')
    [ "${fs:-0}" -gt 0 ] || return 0
    size=$(( fs + want - have ))                             # 照現在格式化佔掉的比例補回來
    [ "$size" -gt "$(stat -c %s "$IMG")" ] && truncate -s "$size" "$IMG"
    { luks_grow >/dev/null 2>&1 && resize2fs "$dev" >/dev/null 2>&1; } || return 0
  done
}

# 雲端硬碟程式是用一般使用者（編號 1000）在跑；用 root 放進去的檔案它刪不掉、也改不了。
# 這裡把擁有者統一改回來（只改不對的，檔案很多也很快）。
fix_owner() {
  mountpoint -q "$MNT" || return 0
  find "$MNT" -xdev \( ! -user 1000 -o ! -group 1000 \) -exec chown -h 1000:1000 {} + 2>/dev/null || true
}

# 刪掉的檔案要把主機硬碟的空間還回去：空間檔不會自己變小，要「還空間」（discard／fstrim）才會。
# 以前沒開，所以雲端裡刪了檔案，哨兵上主機硬碟的用量卻沒有減少。
give_back() {
  mountpoint -q "$MNT" || return 0
  findmnt -no OPTIONS "$MNT" | grep -q discard || mount -o remount,discard "$MNT" 2>/dev/null || true
  fstrim "$MNT" >/dev/null 2>&1 || true            # 把之前刪掉的檔案佔的空間一次還回去
}

# 目前設定的容量（GB）：有記錄就用記錄。
# 舊版沒記錄：空間檔還沒補過時剛好是整數 GB，那就是設定的大小，順便記下來；
# 已經補過（不是整數 GB）就看不出原本設多少，不要猜，免得每次更新都再補一次、越補越大。
saved_gb() {
  local g sz; g="$(get_conf CLOUD_GB)"
  if [[ "$g" =~ ^[0-9]+$ ]] && [ "$g" -gt 0 ]; then echo "$g"; return; fi
  sz=0; [ -f "$IMG" ] && sz=$(stat -c %s "$IMG")
  if [ "$sz" -gt 0 ] && [ $(( sz % 1073741824 )) -eq 0 ]; then
    set_conf CLOUD_GB $(( sz / 1073741824 )); echo $(( sz / 1073741824 ))
  else echo 0; fi
}

diagnose() {
  local port="$LOCAL_PORT" dom; dom="$(get_conf DOMAIN)"
  echo "── 雲端硬碟檢查 ──"
  if mountpoint -q "$MNT"; then echo "✅ 存放空間：已掛好（$(df -h --output=used,size "$MNT" | tail -1 | awk '{print $1" / "$2}')）"
  else echo "❌ 存放空間沒有掛上：systemctl status srv-cloud.mount"; fi
  if is_enc; then echo "✅ 整顆加密：有（鑰匙 $KEY）"; [ -s "$KEY" ] || echo "❌ 找不到鑰匙 $KEY：從每日備份還原"
  else echo "❌ 整顆加密：沒有"; fi
  if mountpoint -q "$MNT"; then
    local bad; bad="$(find "$MNT" -xdev \( ! -user 1000 -o ! -group 1000 \) 2>/dev/null | wc -l || true)"
    if [ "$bad" -gt 0 ]; then echo "❌ 有 $bad 個檔案或資料夾雲端硬碟刪不掉（是用 root 放進去的），執行 sudo bash cloud.sh 整理 就會修好"; fi
  fi
  local st; st="$(docker ps -a --filter "name=^$NAME\$" --format '{{.Status}}')"
  if [ -z "$st" ]; then echo "❌ 雲端硬碟程式不存在，請重新執行：bash cloud.sh 容量"
  else echo "ℹ️ 雲端硬碟程式：$st"; fi
  if curl -fsS -o /dev/null --max-time 3 "http://127.0.0.1:$port/cloud/health"; then echo "✅ 主機內部連得到雲端硬碟（連接埠 $port）"
  else echo "❌ 主機內部連不到雲端硬碟（連接埠 $port），最後的訊息："; docker logs --tail 20 "$NAME" 2>&1 | sed 's/^/   /'; fi
  if [ -n "$dom" ]; then
    local hp; hp="$(get_conf HTTPS_PORT)"; hp="${hp:-443}"
    if grep -qs 'vps-sentinel.d' /etc/caddy/sites/vps-sentinel.caddy && [ -f /etc/caddy/sites/vps-sentinel.d/cloud.caddy ]; then echo "✅ 加密連線設定：有接上"
    else echo "❌ 加密連線設定沒接上，請重新執行：bash cloud.sh 容量"; fi
    systemctl is-active --quiet caddy && echo "✅ Caddy 有在跑" || echo "❌ Caddy 沒在跑：systemctl status caddy"
    local code; code="$(curl -sk -o /dev/null -w '%{http_code}' --max-time 5 --resolve "$dom:$hp:127.0.0.1" "https://$dom:$hp/cloud/health" || true)"
    [ "$code" = 200 ] && echo "✅ 透過網域連得到" || echo "❌ 透過網域連不到（代碼 ${code:-無回應}）"
    echo "👉 請用這個網址：$(get_conf CLOUD_URL)"
    echo "   （跟哨兵用同一個連接埠 $hp，不用另外開）"
  else
    local sp; sp="$(get_conf PORT)"; sp="${sp:-8787}"
    local code; code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://127.0.0.1:$sp/cloud/health" || true)"
    [ "$code" = 200 ] && echo "✅ 透過哨兵的連接埠 $sp 連得到" || echo "❌ 透過哨兵連不到（代碼 ${code:-無回應}），請先更新哨兵：齒輪 →「軟體更新」"
    echo "👉 請用這個網址：$(get_conf CLOUD_URL)"
    echo "   （跟哨兵用同一個連接埠 $sp，不用另外開）"
  fi
}

show_login() {
  echo "   登入：不用另外的密碼，在哨兵網頁上點磁碟卡片的「☁ 雲端」就會自動登入"
  echo "        （直接打開上面的網址也可以，會先請你登入哨兵）"
}

ensure_mounted() {
  mountpoint -q "$MNT" && return 0
  [ -f "$IMG" ] || return 0
  echo "▶ 雲端硬碟空間目前未掛載，嘗試重新解鎖並掛載…"
  systemctl reset-failed vps-cloud-unlock.service srv-cloud.mount 2>/dev/null || true
  if [ -e "/dev/mapper/$MAP" ]; then systemctl start vps-cloud-unlock.service 2>/dev/null || true
  else systemctl restart vps-cloud-unlock.service 2>/dev/null || true; fi      # 服務寫著「好了」但沒真的解鎖：要重開才會再解一次
  systemctl start srv-cloud.mount 2>/dev/null || true
  mountpoint -q "$MNT" || { echo "❌ 雲端硬碟空間掛載失敗：systemctl status vps-cloud-unlock.service srv-cloud.mount"; return 1; }
  docker ps -q --filter "name=^$NAME\$" | grep -q . && docker restart "$NAME" >/dev/null 2>&1 || true
  echo "✅ 已重新掛載雲端硬碟空間"
}

case "${1:-}" in
  密碼|password|換密碼|reset)
    echo "雲端硬碟已經改成跟哨兵一起登入，不需要另外的密碼了。"
    echo "要換密碼的話，換的是哨兵的密碼：到哨兵網頁的「設定 → 主機維護 → 換一組新密碼」"
    exit 0 ;;
  檢查|check)
    diagnose; exit 0 ;;
  更新|update)
    [ -f "$APP/data/config.yaml" ] || { echo "還沒安裝雲端硬碟"; exit 1; }
    hold_lock; fix_units
    ensure_mounted || exit 1
    echo "▶ 下載官方最新的穩定版…"
    OLD_IMG="$(docker inspect -f '{{.Image}}' "$NAME" 2>/dev/null || true)"
    docker pull -q "$IMAGE" >/dev/null || { echo "❌ 下載失敗"; exit 1; }
    top_up "$(saved_gb)"; fix_owner; give_back
    run_container
    if ! wait_ready; then                             # 新版跑不起來：換回原本那一版
      [ -n "$OLD_IMG" ] || exit 1
      echo "▶ 新版打不開，換回原本的版本…"
      run_container "$OLD_IMG"
      wait_ready && echo "↩️ 已換回原本的版本，雲端硬碟照常可以用"
      exit 1
    fi
    docker image prune -f >/dev/null 2>&1 || true      # 清掉舊版的映像檔，省空間
    need_ff
    [ "$FF_NEW" = 1 ] && { systemctl restart vps-sentinel-lite 2>/dev/null || true; }   # 哨兵啟動時就決定用哪個 ffmpeg：重開才會改用剛裝的
    echo "✅ 雲端硬碟已更新到最新版（檔案和帳號都保留）"; exit 0 ;;
  整理|tidy)                                         # 哨兵更新時會自動跑：補足容量、修好刪不掉的檔案
    [ -f "$APP/data/config.yaml" ] || exit 0
    hold_lock; fix_units
    ensure_mounted || exit 1
    command -v resize2fs >/dev/null || exit 0
    top_up "$(saved_gb)"; fix_owner; give_back
    echo "✅ 雲端硬碟整理好了（可用空間 $(df -h --output=size "$MNT" 2>/dev/null | tail -1 | tr -d ' ')）"; exit 0 ;;
  移除|remove)
    hold_lock
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    rm -f /etc/caddy/sites/vps-sentinel.d/cloud.caddy
    if command -v caddy >/dev/null; then systemctl reload caddy 2>/dev/null || true; fi
    set_conf CLOUD_URL ""
    systemctl restart vps-sentinel-lite 2>/dev/null || true
    echo "✅ 已移除雲端硬碟程式。你的檔案還在 $MNT（空間檔：$IMG）"
    echo "   要連檔案一起刪掉：systemctl disable --now srv-cloud.mount && rm -rf $BASE $MOUNT_UNIT"
    exit 0 ;;
esac

SIZE="${1:-}"
if ! [[ "$SIZE" =~ ^[0-9]+$ ]] || [ "$SIZE" -lt 1 ]; then
  echo "用法：sudo bash cloud.sh 容量（GB）"
  echo "例如：sudo bash cloud.sh 50   ← 雲端硬碟最多放 50 GB"
  exit 1
fi

hold_lock

# ── 1. Docker ──
if ! command -v docker >/dev/null; then
  echo "▶ 安裝 Docker…"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq >/dev/null 2>&1 || true
  apt-get install -y -qq ca-certificates curl gnupg >/dev/null 2>&1 || true
  DISTRO="$(grep -E '^ID=' /etc/os-release 2>/dev/null | head -1 | cut -d= -f2 | tr -d '"'\''[:space:]' || true)"
  CODENAME="$(grep -E '^VERSION_CODENAME=' /etc/os-release 2>/dev/null | head -1 | cut -d= -f2 | tr -d '"'\''[:space:]' || true)"
  if [ -n "$CODENAME" ] && [[ "$DISTRO" =~ ^(ubuntu|debian)$ ]] \
     && install -m 0755 -d /etc/apt/keyrings \
     && curl -fsSL "https://download.docker.com/linux/${DISTRO}/gpg" | gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg 2>/dev/null \
     && chmod a+r /etc/apt/keyrings/docker.gpg \
     && printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/%s %s stable\n' \
        "$(dpkg --print-architecture)" "$DISTRO" "$CODENAME" > /etc/apt/sources.list.d/docker.list \
     && apt-get update -qq >/dev/null 2>&1 \
     && apt-get install -y -qq docker-ce docker-ce-cli containerd.io >/dev/null 2>&1; then
    true
  else
    rm -f /etc/apt/sources.list.d/docker.list
    apt-get update -qq >/dev/null 2>&1 || true
    apt-get install -y -qq docker.io >/dev/null 2>&1 || { echo "❌ Docker 安裝失敗"; exit 1; }
  fi
fi
command -v resize2fs >/dev/null || { apt-get update -qq && apt-get install -y -qq e2fsprogs; }
need_ff
need_crypt || exit 1
if [ -f "$IMG" ] && ! is_enc; then echo "❌ 這個雲端硬碟沒有加密：先用 4.24 版的「加密」把它換成加密的"; exit 1; fi

# ── 2. 固定大小的空間 ──
install -d "$BASE" "$MNT"
cur_gb=0
[ -f "$IMG" ] && cur_gb=$(( $(stat -c %s "$IMG") / 1073741824 ))
if [ -f "$IMG" ] && mountpoint -q "$MNT"; then      # 空間檔會比設定大一點（補格式化佔掉的），看實際可用的空間
  cur_gb=$(( ($(df -B1 --output=size "$MNT" | tail -1 | tr -d ' ') + 536870912) / 1073741824 ))
fi
free_gb=$(( $(df --output=avail -B1 "$BASE" | tail -1) / 1073741824 ))
used_gb=0
[ -f "$IMG" ] && used_gb=$(( $(du -B1 "$IMG" | cut -f1) / 1073741824 ))
if [ "$SIZE" -gt $(( free_gb + used_gb )) ]; then
  echo "❌ 主機硬碟只剩大約 $(( free_gb + used_gb )) GB 可以給雲端硬碟用，請設小一點（例如 $(( (free_gb + used_gb) * 8 / 10 ))）"
  exit 1
fi

if [ ! -f "$IMG" ]; then
  echo "▶ 建立 ${SIZE} GB 的雲端硬碟空間…"
  truncate -s "${SIZE}G" "$IMG"                 # 用多少佔多少，不會一次吃掉 ${SIZE} GB
  make_key || { rm -f "$IMG"; echo "❌ 加密鑰匙做不出來"; exit 1; }
  luks_new "$IMG" "$MAP" || { rm -f "$IMG"; echo "❌ 加密的空間做不出來"; exit 1; }
  cryptsetup close "$MAP"                         # 交給開機的解鎖服務
elif [ "$SIZE" -ne "$cur_gb" ]; then
  if [ "$SIZE" -lt "$cur_gb" ] && mountpoint -q "$MNT"; then
    in_use_gb=$(( $(df --output=used -B1 "$MNT" | tail -1) / 1073741824 + 1 ))
    if [ "$in_use_gb" -ge "$SIZE" ]; then
      echo "❌ 雲端硬碟裡已經放了大約 ${in_use_gb} GB，沒辦法縮小到 ${SIZE} GB"
      exit 1
    fi
  fi
  echo "▶ 把雲端硬碟從 ${cur_gb} GB 改成 ${SIZE} GB（大約幾秒鐘，期間暫時打不開）…"
  trap 'echo "❌ 調整容量沒有成功，已把雲端硬碟重新打開"; systemctl start srv-cloud.mount 2>/dev/null; docker start "$NAME" >/dev/null 2>&1' EXIT   # 中途失敗：掛回去、重新打開
  docker stop "$NAME" >/dev/null 2>&1 || true
  systemctl stop srv-cloud.mount 2>/dev/null || true
  mountpoint -q "$MNT" && umount "$MNT"
  # 解鎖著改（空間檔、解鎖的磁碟、檔案系統三層一起）
  systemctl start vps-cloud-unlock.service 2>/dev/null || true
  DEV="/dev/mapper/$MAP"
  e2fsck -f -y "$DEV" >/dev/null 2>&1 || true
  if [ "$SIZE" -gt "$cur_gb" ]; then
    [ $(( SIZE * 1073741824 )) -gt "$(stat -c %s "$IMG")" ] && truncate -s "${SIZE}G" "$IMG"
    luks_grow >/dev/null; resize2fs "$DEV" >/dev/null
  else
    resize2fs "$DEV" "$(( SIZE * 1024 - 32 ))M" >/dev/null       # 留 32 MB 給加密的檔頭
    cryptsetup resize --key-file "$KEY" --size $(( (SIZE * 1024 - 32) * 2048 )) "$MAP"
    truncate -s "${SIZE}G" "$IMG"; luks_grow >/dev/null
  fi
  trap - EXIT
fi

write_units
# 開機時先掛好空間，Docker 才啟動，避免檔案被寫到錯的地方
install -d /etc/systemd/system/docker.service.d
printf '[Unit]\nWants=srv-cloud.mount\nAfter=srv-cloud.mount\n' > /etc/systemd/system/docker.service.d/vps-cloud.conf
systemctl daemon-reload
systemctl enable --now vps-cloud-unlock.service >/dev/null 2>&1 || true
systemctl enable --now srv-cloud.mount >/dev/null 2>&1
mountpoint -q "$MNT" || { echo "❌ 雲端硬碟空間掛載失敗：journalctl -u srv-cloud.mount"; exit 1; }
rm -rf "$MNT/lost+found" 2>/dev/null || true
top_up "$SIZE"
fix_owner
give_back
set_conf CLOUD_GB "$SIZE"

# ── 3. FileBrowser Quantum ──
install -d -o 1000 -g 1000 "$APP/data" "$APP/data/tmp"
rm -f "$APP/admin-password"                      # 舊版留下的密碼檔，改成跟哨兵一起登入後用不到了
TRUST=false; [ -n "$(get_conf DOMAIN)" ] && TRUST=true      # 有網域時前面有 Caddy 轉送
cat > "$APP/data/config.yaml" <<EOF
http:
  port: 80
  baseURL: "/cloud"
  trustProxyHeaders: $TRUST
server:
  cacheDir: /home/filebrowser/data/tmp
  sources:
    - path: /folder
      name: "雲端硬碟"
      config:
        defaultEnabled: true
        defaultPermissions:        # 只有主人一個人用：上傳、下載、修改、刪除都可以
          view: true
          download: true
          modify: true
          delete: true
          create: true
auth:
  tokenExpirationHours: 720        # 登入一次可以用 30 天
  adminUsername: owner             # 由哨兵登入的主人帳號
  methods:
    password:
      enabled: false               # 不用另外的密碼：只能經過哨兵進來
    proxy:
      enabled: true
      header: X-Sentinel-User      # 哨兵確認你已登入後，才會帶上這個標頭（外面送來的同名標頭會被哨兵丟掉）
frontend:
  name: "雲端硬碟"
EOF
chown 1000:1000 "$APP/data/config.yaml"
echo "▶ 下載並啟動雲端硬碟程式（第一次會比較久）…"
docker pull -q "$IMAGE" >/dev/null || { echo "❌ 下載雲端硬碟程式失敗，請確認主機能連到 ghcr.io"; exit 1; }
run_container
wait_ready || exit 1

# ── 4. 網址 ──
DOMAIN="$(get_conf DOMAIN)"
if [ -n "$DOMAIN" ] && [ -f /etc/caddy/sites/vps-sentinel.caddy ]; then
  HTTPS_PORT="$(get_conf HTTPS_PORT)"; HTTPS_PORT="${HTTPS_PORT:-443}"
  SITE_FILE=/etc/caddy/sites/vps-sentinel.caddy
  install -d /etc/caddy/sites/vps-sentinel.d
  [ -f /etc/caddy/sites/vps-sentinel.d/00-keep.caddy ] || echo "# 附加功能的設定放這個資料夾" > /etc/caddy/sites/vps-sentinel.d/00-keep.caddy
  if ! grep -q 'vps-sentinel.d' "$SITE_FILE"; then      # 舊版的設定：改成可以掛附加功能的寫法
    SITE="$(grep -m1 '{$' "$SITE_FILE" | sed 's/ *{$//')"
    PORT_NOW="$(get_conf PORT)"
    cat > "$SITE_FILE" <<EOF
# 哨站（由安裝腳本產生）
$SITE {
	tls {
		protocols tls1.3
	}
	header Strict-Transport-Security "max-age=31536000"
	encode gzip
	import /etc/caddy/sites/vps-sentinel.d/*.caddy
	handle {
		reverse_proxy 127.0.0.1:${PORT_NOW:-8787}
	}
}
EOF
  fi
  cat > /etc/caddy/sites/vps-sentinel.d/cloud.caddy <<EOF
# 雲端硬碟（由 cloud.sh 產生）
handle /cloud* {
	reverse_proxy 127.0.0.1:$(get_conf PORT | grep . || echo 8787)
}
EOF
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 || {
    rm -f /etc/caddy/sites/vps-sentinel.d/cloud.caddy        # 不留下壞掉的設定，免得下次 Caddy 重新啟動整個網站打不開
    echo "❌ Caddy 設定有問題：caddy validate --config /etc/caddy/Caddyfile"; exit 1; }
  systemctl reload caddy 2>/dev/null || systemctl restart caddy
  if [ "$HTTPS_PORT" = 443 ]; then URL="https://$DOMAIN/cloud/"; else URL="https://$DOMAIN:$HTTPS_PORT/cloud/"; fi
else
  IP="$(curl -s4 --max-time 4 https://ifconfig.me || hostname -I | awk '{print $1}')"
  SP="$(get_conf PORT)"; SP="${SP:-8787}"
  DD="$(get_conf DATA_DIR)"
  if [ -f "${DD:-/var/lib/vps-sentinel-lite}/tls/cert.pem" ]; then URL="https://$IP:$SP/cloud/"   # 由哨兵轉送，跟哨兵同一個連接埠
  else URL="http://$IP:$SP/cloud/"; fi
fi

# ── 5. 告訴哨兵 ──
set_conf CLOUD_URL "$URL"
set_conf CLOUD_DIR "$MNT"
set_conf CLOUD_PORT "$LOCAL_PORT"
systemctl restart vps-sentinel-lite 2>/dev/null || true

echo
echo "✅ 雲端硬碟好了（最多 ${SIZE} GB）"
echo "   網址：$URL"
show_login
echo
echo "   改容量：  sudo bash cloud.sh 新的GB數"
echo "   連不上時：sudo bash cloud.sh 檢查"
case "$URL" in http:*) echo "   ⚠️ 這台沒有設定網域，連線沒有加密" ;; esac

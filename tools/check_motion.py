#!/usr/bin/env python3
"""Conservative zero-dependency guard. Review false positives; not a parser/security boundary."""
import argparse, fnmatch, hashlib, json, re, sys
from pathlib import Path

EXTS = {'.css','.scss','.sass','.less','.styl','.js','.jsx','.ts','.tsx','.mjs','.cjs','.vue','.svelte','.html','.htm','.jinja','.jinja2','.j2','.astro','.svg'}
SKIP = {'.git','node_modules','dist','build','coverage','.next','.nuxt','.venv','venv','vendor','__pycache__'}
RULES = {
 'css-motion': r'(?i)(?<![\w-])(?:-webkit-)?(?:animation(?:-[a-z-]+)?|transition(?:-[a-z-]+)?|scroll-behavior|view-transition-name)\s*:',
 'keyframes': r'(?i)@(?:-webkit-)?keyframes\b',
 'inline-style-motion': r'\b(?:animation(?:Name|Duration|Delay|TimingFunction|IterationCount|FillMode|PlayState)?|transition(?:Property|Duration|Delay|TimingFunction)?|scrollBehavior|viewTransitionName)\s*[=:]',
 'motion-api': r'\.\s*(?:animate|startViewTransition)\s*\(|\bnew\s+(?:Animation|KeyframeEffect)\s*\(|\b(?:requestAnimationFrame)\s*\(',
 'motion-library': r'[\'\"](?:framer-motion|motion(?:/[^\'\"]*)?|gsap(?:/[^\'\"]*)?|animejs(?:/[^\'\"]*)?|@react-spring/[^\'\"]*|lottie-web|@lottiefiles/[^\'\"]*)[\'\"]',
 'utility-or-framework-motion': r'(?<![\w-])(?:animate-(?!none\b)[\w\[\]-]+|transition-(?!none\b)[\w\[\]-]+|duration-\d+|ease-(?:in|out|in-out|linear)|motion-safe:|scroll-smooth|x-transition\b|v-motion\b|<motion\.|<Transition\b|<AnimatePresence\b|<animate(?:Transform|Motion)?\b)',
 'token-override': r'--sm-(?:fast-01|fast-02|moderate-01|moderate-02|standard|enter|exit)\s*:',
}

POLICY='design-system/motion.policy.json'
NEED=('id','path','rules','reason','approved_by','approved_on')

def load_exceptions(root):
    """擁有者核准的例外（policy 的 exceptions）：每條要寫明 id、檔案、規則名稱、原因、誰核准、哪天。
    太寬的（整個專案、萬用字元規則、沒寫原因）不收，會當成問題回報。回傳（有效的例外, 問題清單）。"""
    good, bad = [], []
    try: raw = json.loads((root/POLICY).read_text(encoding='utf-8')).get('exceptions') or []
    except (OSError, ValueError) as e: return good, [f'{POLICY}: cannot read exceptions: {e}']
    for e in raw:
        tag = e.get('id', '?') if isinstance(e, dict) else '?'
        if not isinstance(e, dict) or any(not e.get(k) for k in NEED) or not isinstance(e['rules'], list):
            bad.append(f'{POLICY}: exception {tag} is incomplete (needs {", ".join(NEED)})'); continue
        pth = str(e['path'])
        if '**' in pth or not pth.strip('*/?') or not re.search(r'[\w-]+\.[a-z]+$', pth) or any(r not in RULES for r in e['rules']) or not e['rules']:
            bad.append(f'{POLICY}: exception {tag} is too broad or names an unknown rule'); continue
        good.append(e)
    return good, bad

def excepted(rel, rule, exceptions):
    return any(fnmatch.fnmatchcase(rel, e['path']) and rule in e['rules'] for e in exceptions)

def scan(root, lock, use_exceptions=True):
    findings=[]
    exc = []
    if use_exceptions:
        exc, bad = load_exceptions(root); findings += bad
    for rel, expected in lock.items():
        p=root/rel
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
            findings.append(f'{rel}: protected file missing or changed')
    approved={'design-system/motion.tokens.css','design-system/motion.presets.css'}
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in EXTS: continue
        rel=p.relative_to(root).as_posix()
        if any(x in SKIP for x in p.relative_to(root).parts) or rel in approved: continue
        try: s=p.read_text(encoding='utf-8')
        except (UnicodeError,OSError):
            findings.append(f'{rel}: unreadable source'); continue
        for rule, pattern in RULES.items():
            if excepted(rel, rule, exc): continue
            for m in re.finditer(pattern,s):
                line=s.count('\n',0,m.start())+1
                findings.append(f'{rel}:{line}: {rule}: {m.group(0)[:90]}')
    return findings

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',type=Path,default=Path('.')); ap.add_argument('--report-only',action='store_true'); ap.add_argument('--no-exceptions',action='store_true',help='list everything, ignoring approved exceptions'); a=ap.parse_args()
    root=a.root.resolve(); lockpath=root/'design-system/motion.lock.json'
    try: lock=json.loads(lockpath.read_text())
    except (OSError,ValueError) as e: print(f'Cannot read lock: {e}',file=sys.stderr); return 2
    issues=scan(root,lock,not a.no_exceptions)
    for i in issues: print(i)
    print(f'Motion guard: {len(issues)} findings'+(' (report-only)' if a.report_only else ''))
    return int(bool(issues) and not a.report_only)
if __name__=='__main__': sys.exit(main())

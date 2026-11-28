#!/usr/bin/env python3
"""Conservative zero-dependency guard. Review false positives; not a parser/security boundary."""
import argparse, hashlib, json, re, sys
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

def scan(root, lock):
    findings=[]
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
            for m in re.finditer(pattern,s):
                line=s.count('\n',0,m.start())+1
                findings.append(f'{rel}:{line}: {rule}: {m.group(0)[:90]}')
    return findings

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',type=Path,default=Path('.')); ap.add_argument('--report-only',action='store_true'); a=ap.parse_args()
    root=a.root.resolve(); lockpath=root/'design-system/motion.lock.json'
    try: lock=json.loads(lockpath.read_text())
    except (OSError,ValueError) as e: print(f'Cannot read lock: {e}',file=sys.stderr); return 2
    issues=scan(root,lock)
    for i in issues: print(i)
    print(f'Motion guard: {len(issues)} findings'+(' (report-only)' if a.report_only else ''))
    return int(bool(issues) and not a.report_only)
if __name__=='__main__': sys.exit(main())

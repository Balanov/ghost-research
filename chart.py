"""Vector evidence plate for repository readers. One marker per timed round."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from reproduce import derive


def plate(data):
    parts=['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="420" viewBox="0 0 1160 420" role="img" aria-label="One pass won 83 of 90 paired inventory rounds. Filled markers are wins.">',
    '<rect width="1160" height="420" rx="24" fill="#f8f6ee"/>',
    '<g font-family="monospace" fill="#126556" font-size="16"><text x="50" y="62">GHOST  /  RESEARCH NOTES</text><text x="50" y="342">100 PyPI releases · 1 machine</text><text x="50" y="374">CPython 3.15.3 · Windows x64</text></g>',
    '<g fill="#193833" font-family="Georgia,serif"><text x="48" y="147" font-size="51">Cache or one pass?</text><text x="47" y="245" font-size="88" fill="#126556">'+str(data['wins'])+' / 90</text><text x="50" y="282" font-size="25">rounds favored one pass.</text></g>',
    '<g font-family="monospace" font-size="16"><text x="556" y="62" fill="#126556">● One pass</text><text x="733" y="62" fill="#a64325">○ Cache</text></g>']
    for i,r in enumerate(data['rounds']):
        y=93+(i//15)*44+(17 if i>=45 else 0);x=555+(i%15)*37
        if i%15==0:parts.append(f'<text x="507" y="{y+21}" font-family="monospace" font-size="15" fill="#506760">{"AB"[r["batch"]-1]}{r["worker"]}</text>')
        win=r['grouped']<r['cached'];fill,stroke,eye=('#126556','#126556','#fffef9') if win else ('#faebdf','#a64325','#a64325')
        parts.append(f'<g transform="translate({x} {y})"><path d="M2 29V14C2 -1 26 -1 26 14V29L20 26L14 30L8 26Z" fill="{fill}" stroke="{stroke}" stroke-width="2.1" stroke-linejoin="round"/><g fill="{eye}"><ellipse cx="10" cy="15" rx="1.9" ry="3"/><ellipse cx="18" cy="15" rx="1.9" ry="3"/></g></g>')
    return ''.join(parts)+'</svg>'

if __name__=='__main__':
    (Path(__file__).resolve().parent/'assets/rounds.svg').write_text(plate(derive()),encoding='utf8')

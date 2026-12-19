"""One command for everything.   python run.py            shows the list
                                python run.py <name> ...  runs it (extra words are passed on)
"""
import os
import subprocess
import sys
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ROOT, '.venv', 'Scripts', 'python.exe')
PY = PY if os.path.exists(PY) else sys.executable

S, C, O = 'src/segmentation/', 'src/scanning/', 'src/ocr/'
CMD = {
    'Segmentation': {
        'prepare': (S + 'prep.py', 'PDFs to clean, straight pages (2-7 min). Rewrites results/segmentation/pages'),
        'check': ('tests/check_pages.py', 'must say OK after prepare'),
        'lines': (S + 'segment.py', 'find text lines and margin marks'),
        'compare': (S + 'compare_app.py', 'drop a PDF and compare region finders at http://127.0.0.1:7861'),
        'by-type': (S + 'by_type.py', 'which model finds diagrams, tables, formulas (16 pages)'),
        'layout': (S + 'layout.py', 'untrained region model, baseline (GPU)'),
        'read-labels': (S + 'read_labels.py', 'read the margin marks (GPU, about 15 min first time)'),
        'choose-gold': (S + 'gold.py', 'choose the 100 pages to label (fixed choice)'),
        'build-tool': (S + 'make_tool.py', 'rebuild the labelling tool and the viewer'),
        'test-metrics': (S + 'box_metrics.py', 'self-check of the box scores'),
    },
    'Scan quality': {
        'quality': (C + 'quality.py', 'light, sharpness, contrast per page'),
        'right-edge': (C + 'right_edge.py', 'is the right paper edge in the scan?'),
        'right-edge-report': (C + 'right_edge_report.py', 'list and picture gallery'),
        'scan-test': (C + 'scan_test.py', 'cost of each scan defect (GPU; resumes at 141 of 380)'),
    },
    'Text reading (OCR)': {
        'app': (O + 'app/app.py', 'upload app at http://127.0.0.1:7860'),
        'demo': (O + 'evaluate/demo.py', 'run models and open a comparison'),
        'evaluate': (O + 'evaluate/run_eval.py', '<manifest.csv> <model> ...'),
        'split-pdfs': (O + 'evaluate/profile_pages.py', '<folder with PDFs> <project folder>'),
        'make-manifest': (O + 'evaluate/make_manifest.py', '<out.csv> [pages per booklet]'),
        'line-scores': (O + 'evaluate/line_eval.py', '<model> <manifest.csv>'),
        'agreement': (O + 'evaluate/agreement.py', 'how far the models agree'),
        'report': (O + 'reports/hub.py', 'rebuild the main results page'),
    },
}
CMD['Dashboard'] = {'dashboard': ('src/dashboard/build.py', 'rebuild the status dashboard from the result files')}
OPEN = {
    'open-dashboard': ('results/dashboard/index.html', 'status dashboard'),
    'open-tool': ('results/segmentation/label/label_tool.html', 'labelling tool'),
    'open-viewer': ('results/segmentation/view/index.html', 'segmentation results'),
    'open-edges': ('results/scanning/private/right_edge_gallery.html', 'pages whose right edge is missing'),
    'open-report': ('results/ocr/pages/index.html', 'main OCR results page'),
}


def main():
    flat = {k: v[0] for g in CMD.values() for k, v in g.items()}
    name = sys.argv[1] if len(sys.argv) > 1 else ''
    if name in OPEN:
        webbrowser.open('file:///' + os.path.join(ROOT, OPEN[name][0]).replace('\\', '/'))
        return 0
    if name in flat:
        if name == 'app':
            print('Open http://127.0.0.1:7860 when it says it is running. Ctrl+C stops it.')
        args = [os.path.abspath(a) if os.path.exists(a) else a for a in sys.argv[2:]]      # files keep working from any folder
        return subprocess.call([PY, '-X', 'utf8', flat[name], *args], cwd=ROOT)
    for g, v in list(CMD.items()) + [('Open in the browser', OPEN)]:
        print('\n' + g)
        for k, (_, d) in v.items():
            print(f'  {k:18s} {d}')
    print('\nExample: python run.py open-tool')
    return 1 if name else 0


if __name__ == '__main__':
    sys.exit(main())

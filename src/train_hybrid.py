"""Rebuild the Phase 15 classifier from the repository root.

Install requirements.txt first. The project expects all-MiniLM-L6-v2 in
models/sentence_transformer. On a fresh clone only, provision it once online:
python -c "from sentence_transformers import SentenceTransformer as ST; ST('sentence-transformers/all-MiniLM-L6-v2').save('models/sentence_transformer')"

python -m src.train_hybrid          # create a missing hybrid model
python -m src.train_hybrid --check  # compare with your own trusted local model

Training uses 64 synthetic examples. The 16 public titles are for exploratory
validation only. Batch C and private intake data are never read. Use the same
encoder weights and dependency versions to reproduce previous predictions.
"""
import argparse
import csv
import tempfile
from collections import Counter
from pathlib import Path

import joblib
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score
from sklearn.preprocessing import normalize
from sklearn.svm import LinearSVC
from threadpoolctl import threadpool_limits

from .classifier import BASE_DIR, HYBRID_PATH, HybridClassifier, clean_text
from .semantic_detector import generate_embeddings


def read(name):
    with (BASE_DIR / 'data' / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def dataset():
    base = read('sample/announcements.csv')
    extra = read('phase15/batch_A.csv')
    val = read('phase15/public_headlines_validation.csv')
    train = base + extra
    labels = {r['category'] for r in base}
    if len(labels) != 8:
        raise ValueError('Expected eight categories')
    for rows, count in [(base, 4), (extra, 4), (val, 2)]:
        if Counter(r['category'] for r in rows) != dict.fromkeys(labels, count):
            raise ValueError('Unexpected category distribution')
    if any(r['data_origin'] != 'synthetic' or r.get('split', 'train') != 'train'
           for r in train):
        raise ValueError('Expected synthetic training rows only')
    if any((r['data_origin'], r['split'], r['text_scope']) !=
           ('real', 'validation', 'headline_only') for r in val):
        raise ValueError('Unexpected validation data')
    ids = [r['event_id'].strip() for r in extra + val]
    titles = [clean_text(r['title']) for r in train + val]
    bodies = [clean_text(r['description']) for r in train]
    for values in (ids, titles, bodies):
        if not all(values) or len(set(values)) != len(values):
            raise ValueError('Empty or repeated event ID, title or description')
    return train, val


def fit(rows):
    texts = [clean_text(r['title'] + ' ' + r['description']) for r in rows]
    word = TfidfVectorizer(ngram_range=(1, 2), max_features=5000, sublinear_tf=True)
    char = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5),
                           max_features=20000, sublinear_tf=True)
    lexical = normalize(hstack([word.fit_transform(texts), char.fit_transform(texts)],
                               format='csr'))
    semantic = csr_matrix(generate_embeddings(texts))
    features = normalize(hstack([lexical, semantic], format='csr'))
    svm = LinearSVC(C=10, random_state=42, max_iter=10000)
    svm.fit(features, [r['category'] for r in rows])
    return dict(word=word, char=char, svm=svm, encoder_path='models/sentence_transformer')


def run(check):
    path = Path(HYBRID_PATH)
    if check and not path.is_file():
        raise SystemExit('No installed hybrid model to check')
    if not check and path.exists():
        raise SystemExit('Existing model preserved. Use --check to compare predictions.')
    train, val = dataset()
    bundle = fit(train)
    titles = [clean_text(r['title']) for r in val]
    expected = [r['category'] for r in val]
    pred = list(HybridClassifier(bundle).predict(titles))
    print(f'Public headlines: {sum(a == b for a, b in zip(pred, expected))}/16 correct')
    print(f'Macro F1: {f1_score(expected, pred, average="macro"):.4f}')
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder) / 'candidate.joblib'
        joblib.dump(bundle, temp, compress=3)
        if list(HybridClassifier(joblib.load(temp)).predict(titles)) != pred:
            raise SystemExit('Reload verification failed')
        if check:
            previous = HybridClassifier(joblib.load(path))
            matches = sum(a == b for a, b in zip(previous.predict(titles), pred))
            print(f'Installed prediction agreement: {matches}/16')
            if matches != len(val):
                raise SystemExit('Predictions differ. Installed model unchanged.')
            print('Check passed. Installed model unchanged.')
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        data = temp.read_bytes()
        with path.open('xb') as f:
            f.write(data)
        print('Saved', path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Rebuild or check the hybrid classifier')
    parser.add_argument('--check', action='store_true')
    with threadpool_limits(limits=1):
        run(parser.parse_args().check)

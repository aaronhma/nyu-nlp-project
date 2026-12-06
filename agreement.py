import sys
from itertools import combinations
from pathlib import Path
import xml.etree.ElementTree as ET

import pandas as pd
from sklearn.metrics import cohen_kappa_score

# Run: python agreement.py 
folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('annotations')
output = Path(__file__).resolve().parent / 'agreement_results'
output.mkdir(exist_ok=True)
annotators = ['pk', 'am', 'ek', 'af']
rows = []

# Read the sampled = "yes" citations from each annotated file.
for file in sorted(folder.rglob('*_annotated_*.xml')):
    opinion, suffix = file.stem.split('_annotated_')
    annotator = suffix.split('(')[0]  
    if annotator not in annotators:
        continue
    for citation in ET.parse(file).iter('citation'):
        if citation.get('sampled') == 'yes':
            rows.append({'opinion_id': opinion,
                         'citation_id': citation.get('id'),
                         'citation': citation.get('text'),
                         'annotator': annotator,
                         'function': citation.get('function'),
                         'unclear': citation.get('unclear'),
                         'comment': citation.get('comment', '')})

data = pd.DataFrame(rows)
data['function'] = data['function'].replace(['unlabeled', ''], None)
keys = ['opinion_id', 'citation_id']
assert not data.duplicated(keys + ['annotator']).any(), 'Duplicate annotation'
assert data.groupby(keys)['citation'].nunique().max() == 1, 'Citation text mismatch'

# append annotators' labels side by side.
combined = data[keys + ['citation']].drop_duplicates().set_index(keys)
for name in annotators:
    labels = data[data['annotator'] == name].set_index(keys)
    combined[name] = labels['function']
    combined[name + '_unclear'] = labels['unclear']
    combined[name + '_comment'] = labels['comment']

combined['extraction_error_flag'] = False
for name in annotators:
    combined['extraction_error_flag'] |= combined[name + '_comment'].str.contains(
        'extraction error', case=False, na=False)
combined['n_labels'] = combined[annotators].count(axis=1)
combined['disagreement'] = combined[annotators].nunique(axis=1) > 1
combined.sort_index().to_csv(output / 'combined_annotations.csv')

# Krippendorff's alpha (ignore missing labels)
def krippendorff_alpha(labels):
    observed = 0
    counts = pd.Series(0, index=['support', 'background_neutral',
                                 'distinguish_contrast', 'criticize_reject'])
    for _, row in labels.iterrows():
        votes = row.dropna()
        m = len(votes)
        if m < 2:
            continue
        frequency = votes.value_counts().reindex(counts.index, fill_value=0)
        assert frequency.sum() == m, 'Unknown function label'
        counts += frequency
        observed += (m ** 2 - (frequency ** 2).sum()) / (m - 1)
    n = counts.sum()
    if n < 2:
        return float('nan')
    expected = (n ** 2 - (counts ** 2).sum()) / (n - 1)
    return 1 - observed / expected if expected else float('nan')

# Calculate agreement before and after excluding explicit error flags.
results = []
for sample, subset in [('all_recorded_labels', combined),
                       ('excluding_explicit_extraction_errors',
                        combined[~combined['extraction_error_flag']])]:
    for a, b in combinations(annotators, 2):
        pair = subset[[a, b]].dropna()
        n = len(pair)
        agree = (pair[a] == pair[b]).sum()
        results.append({'sample': sample, 'comparison': a + '-' + b,
                        'n': n, 'agreements': agree,
                        'raw_agreement': agree / n if n else None,
                        'kappa': cohen_kappa_score(pair[a], pair[b]) if n else None})
    complete = subset[annotators].dropna()  # the pilot items every annotator labeled
    n = len(complete)
    agree = (complete.nunique(axis=1) == 1).sum()
    results.append({'sample': sample, 'comparison': 'all_annotators_complete',
                    'n': n, 'agreements': agree,
                    'raw_agreement': agree / n if n else None})
    results.append({'sample': sample, 'comparison': 'krippendorff_alpha',
                    'n': (subset['n_labels'] >= 2).sum(),
                    'alpha': krippendorff_alpha(subset[annotators])})

scores = pd.DataFrame(results)
scores.to_csv(output / 'agreement_scores.csv', index=False)
print('Sampled citations:', len(combined))
print(scores.to_string(index=False))

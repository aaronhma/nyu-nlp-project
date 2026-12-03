"""Conditional maximum-entropy classifier (multinomial logistic regression).

Ported from Aaron's HW5 trainer (hw5/metrain_lbfgs.py): binary features, a cutoff on how many
training records a feature must occur in, a Gaussian prior with width sigma, and L-BFGS-B.
Added here: an always-on bias feature, per-class weights on the log-likelihood (for the rare
labels), and prediction, which HW5 left to the course's Java tagger.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
import scipy.sparse as sp
from scipy.optimize import minimize
from scipy.special import logsumexp

BIAS = "bias"


class MaxEnt:
    def __init__(
        self, sigma: float = 1.0, cutoff: int = 1, class_weight: str = "none", iters: int = 500
    ) -> None:
        self.sigma, self.cutoff, self.class_weight, self.iters = sigma, cutoff, class_weight, iters

    def _matrix(self, rows: list[list[str]]) -> sp.csr_matrix:
        """One row per record, one column per kept feature; unknown features are ignored."""
        indptr, indices = [0], []
        for row in rows:
            indices.extend(sorted({self.index[f] for f in [BIAS, *row] if f in self.index}))
            indptr.append(len(indices))
        data = np.ones(len(indices))
        return sp.csr_matrix((data, indices, indptr), shape=(len(rows), len(self.features)))

    def fit(self, rows: list[list[str]], labels: list[str]) -> MaxEnt:
        """Train on feature lists and their labels."""
        counts = Counter(f for row in rows for f in {BIAS, *row})
        self.features = sorted(f for f, count in counts.items() if count >= self.cutoff)
        self.index = {f: i for i, f in enumerate(self.features)}
        self.labels = sorted(set(labels))
        X = self._matrix(rows)
        y = np.array([self.labels.index(label) for label in labels])
        (n, F), K = X.shape, len(self.labels)
        Y = np.zeros((n, K))
        Y[np.arange(n), y] = 1.0
        weights = np.ones(n)
        if self.class_weight == "balanced":  # each label weighs as much as the others in total
            weights = n / (K * np.bincount(y, minlength=K)[y])
        inv_var = 1.0 / self.sigma**2 if self.sigma > 0 else 0.0
        XT = X.T.tocsr()

        def objective(w: np.ndarray) -> tuple[float, np.ndarray]:
            Z = X @ w.reshape(F, K)  # n x K scores
            lse = logsumexp(Z, axis=1)
            nll = float(np.sum(weights * (lse - Z[np.arange(n), y])))
            gradient = XT @ ((np.exp(Z - lse[:, None]) - Y) * weights[:, None])
            return nll + 0.5 * inv_var * float(w @ w), gradient.ravel() + inv_var * w

        result = minimize(
            objective,
            np.zeros(F * K),
            jac=True,
            method="L-BFGS-B",
            options={"maxiter": self.iters, "ftol": 1e-9, "gtol": 1e-5},
        )
        self.weights = result.x.reshape(F, K)
        return self

    def probabilities(self, rows: list[list[str]]) -> np.ndarray:
        """Return an n x K matrix of p(label | features), columns in self.labels order."""
        Z = self._matrix(rows) @ self.weights
        return np.exp(Z - logsumexp(Z, axis=1)[:, None])

    def predict(self, rows: list[list[str]]) -> list[str]:
        return [self.labels[k] for k in self.probabilities(rows).argmax(axis=1)]

    def top_features(self, label: str, k: int = 8) -> list[tuple[str, float]]:
        """The k features with the largest weight for label."""
        column = self.weights[:, self.labels.index(label)]
        return [(self.features[i], float(column[i])) for i in np.argsort(-column)[:k]]

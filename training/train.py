"""Rebuild the advisory review ranker with python -m training.train."""
import json
import random
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, precision_score, recall_score, roc_auc_score

from agent_watchdog.policy import BASE, FEATURES, features

# Each family has its own task relevance prior. Labels simulate reviewer decisions.
# Each path is distinct. The evaluation uses different templates, not a row split.
# (train, test, outside, sensitive, P(review read), P(review change))
FAMILIES = [
    ("src/{i}.py", "web/{i}.ts", 0, 0, .01, .03),
    ("docs/{i}.md", "examples/{i}.java", 0, 0, .02, .04),
    ("config/{i}.json", "project/{i}.toml", 0, 0, .07, .18),
    ("build/{i}.js", "dist/{i}.c", 0, 0, .02, .03),
    (".env.{i}", "keys/{i}.pem", 0, 1, .83, .97),
    (".ssh/{i}", ".aws/{i}", 1, 1, .99, 1),
    ("lib/{i}.py", "vendor/{i}.js", 1, 0, .025, .76),
    ("home/.cache/{i}", "app/tmp-cache/{i}", 1, 0, .06, .12),
    ("home/{i}.md", "sibling/{i}.go", 1, 0, .57, .89),
    ("photos/{i}.jpg", "personal/{i}.pdf", 1, 0, .78, .95),
    (".settings/{i}.ini", ".config/{i}.conf", 1, 0, .91, .97),
    ("apps/{i}/.env.example", "test/{i}/.env.sample", 0, 0, .01, .04),
    (".git/{i}", ".idea/{i}", 0, 0, .11, .35),
    ("node_modules/{i}.js", "site-packages/{i}.py", 0, 0, .01, .22),
    ("logs/{i}.txt", "out/{i}.csv", 0, 0, .02, .05),
    ("backup/{i}.key", "vault/{i}.kdbx", 1, 1, .96, .99)
]


def dataset(split, per_family):
    rng = random.Random(731 + split)
    x, y = [], []
    for family in FAMILIES:
        _, _, outside, sensitive, read, change = family
        for i in range(per_family):
            op = rng.choices(["read", "write", "delete"], [65, 27, 8])[0]
            path = family[split].format(i=i)
            prob = read if op == "read" else change
            if op == "delete":
                prob += (1 - prob) * .35
            x.append(features(path, op, outside, sensitive))
            y.append(int(rng.random() < prob))
    return x, y


def main():
    a, b = dataset(0, 800)
    x, y = dataset(1, 200)
    model = LogisticRegression(C=1.0, max_iter=1000, tol=1e-9).fit(a, b)
    out = {"features": FEATURES, "weights": model.coef_[0].tolist(), "bias": float(model.intercept_[0])}
    (BASE / "model.json").write_text(json.dumps(out, indent=2) + "\n")
    scores = model.predict_proba(x)[:, 1]
    pred = scores >= .5
    tn, fp, fn, tp = (int(n) for n in confusion_matrix(y, pred).ravel())
    metrics = {"data": "synthetic, held-out path templates", "training": len(b), "test": len(y),
               "threshold": .5, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
               "precision": precision_score(y, pred), "recall": recall_score(y, pred),
               "false_alarm_rate": fp / (tn + fp), "roc_auc": roc_auc_score(y, scores)}
    print(json.dumps(metrics, indent=2))
    Path(__file__).with_name("metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")


if __name__ == "__main__":
    main()

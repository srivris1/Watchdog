"""Path policy and independent, advisory ranking model."""
import json
import math
import os
import sys
from fnmatch import fnmatchcase
from pathlib import Path

import yaml

BASE = Path(__file__).parent
FEATURES = ("outside", "sensitive", "write", "delete", "hidden", "cache",
            "source", "public_sample", "config", "outside_change", "dependency")


def features(path, op, outside, sensitive):
    parts = path.replace("\\", "/").lower().split("/")
    name = parts[-1]
    return [int(x) for x in (
        outside, sensitive, op in ("write", "rename"), op == "delete",
        any(p.startswith(".") for p in parts if p not in (".", "..", "")),
        bool(set(parts) & {".cache", "__pycache__", "tmp-cache", "build", "dist"}),
        name.endswith((".js", ".py", ".rs", ".c", ".ts", ".md", ".java", ".go")),
        name.endswith((".example", ".template", ".sample")),
        name.endswith((".json", ".toml", ".yaml", ".ini", ".cfg", ".conf")),
        outside and op not in ("read", "open"),
        bool(set(parts) & {"node_modules", "site-packages", "lib", "vendor", ".venv"})
    )]


def canonical(path):
    return Path(os.path.realpath(os.path.abspath(os.path.expanduser(path))))


class Policy:
    def __init__(self, root, allow=(), rules=None):
        self.root = canonical(root)
        config = yaml.safe_load((BASE / "rules.yaml").read_text(encoding="utf8"))
        if rules:
            extra = yaml.safe_load(Path(rules).read_text(encoding="utf8"))
            if not isinstance(extra, dict) or set(extra) - set(config):
                raise ValueError("Rule pack accepts sensitive, exceptions and allow only")
            for k, group in extra.get("sensitive", {}).items():
                config["sensitive"].setdefault(k, []).extend(group)
            for k in ("allow", "exceptions"):
                config[k].extend(extra.get(k, []))
        self.exact, self.globs, self.multi = {}, [], []
        for label, patterns in config["sensitive"].items():
            for pat in patterns:
                pat = pat.lower()
                if "/" in pat:
                    self.multi.append(("/" + pat + "/", label))
                elif any(c in pat for c in "*?["):
                    self.globs.append((pat, label))
                else:
                    self.exact[pat] = label
        self.exceptions = set(config["exceptions"])
        self.allow = [canonical(self.root / Path(a).expanduser()) for a in [*allow, *config["allow"]]]
        self.runtime = [canonical(Path(sys.base_prefix) / sub) for sub in ("Lib", "lib", "DLLs")]
        self.model = json.loads((BASE / "model.json").read_text())
        if tuple(self.model["features"]) != FEATURES:
            raise ValueError("Model feature order does not match policy")

    def assess(self, path, op):
        return self.resolved(str(canonical(path)), op)

    def resolved(self, path, op):
        p = Path(path)
        low = p.as_posix().lower()
        segments = [s for s in low.split("/") if s not in self.exceptions]
        reason = next((self.exact[s] for s in segments if s in self.exact), None)
        if not reason:
            reason = next((label for pat,label in self.multi if pat in "/" + low + "/"), None)
        if not reason:
            reason = next((label for pat,label in self.globs if any(fnmatchcase(s,pat) for s in segments)), None)
        inside = p.is_relative_to(self.root)
        allowed = any(p.is_relative_to(a) for a in self.allow)
        outside = not (inside or allowed)
        runtime = outside and op in ("open", "read") and (
            any(p.is_relative_to(a) for a in self.runtime) or
            low.startswith(("/usr/lib/", "/usr/share/locale/", "/lib/", "/system/library/"))
            or low in ("/etc/ld.so.cache", "/dev/null"))
        scope = "project" if inside else "allowed" if allowed else "outside"
        if reason:
            level = "high"
        elif runtime:
            level, reason = "info", "Runtime dependency outside project"
        elif outside:
            level, reason = "review", "Outside approved folders"
        else:
            level, reason = "info", "Project file" if inside else "Allowed path"
        vec = features(p.relative_to(self.root).as_posix() if inside else low, op, outside, level == "high")
        z = self.model["bias"] + sum(x*w for x, w in zip(vec, self.model["weights"]))
        score = round(100 / (1 + math.exp(-z)))
        return dict(path=str(p), scope=scope, level=level, reason=reason, score=score)

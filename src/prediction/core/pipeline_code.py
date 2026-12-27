"""
core/pipeline_code.py — Código reproducible de limpieza, transformación,
combinación, entrenamiento y gráficos para la exportación del análisis.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from core.clustering import ALGORITHMS, CONFIG as CLUSTER, PCA_CONFIG, SCALERS, default_params, unique_name
from core.config import OPTIONS
from core.formats import is_readable
from core.store import dataset_meta, list_meta, load_history, require_dataset

PIPELINE_SECTIONS = ["clean", "transform", "merge", "train", "cluster", "chart"]

_TITLES = {
    "clean": "Limpieza",
    "transform": "Transformaciones",
    "merge": "Combinación",
    "train": "Entrenamiento",
    "cluster": "Clustering y PCA",
    "chart": "Gráficos",
}

_HEADER = [
    "import json",
    "import sqlite3",
    "import urllib.request",
    "",
    "import numpy as np",
    "import pandas as pd",
    "import matplotlib",
    "import matplotlib.pyplot as plt",
    "",
    "matplotlib.rcParams['figure.dpi'] = 110",
    "matplotlib.rcParams['axes.spines.top'] = False",
    "matplotlib.rcParams['axes.spines.right'] = False",
    "",
    "",
    "def cargar(ruta, parte=None):",
    "    ext = ruta.rsplit('.', 1)[-1].lower()",
    "    if ext in ('xlsx', 'xlsm', 'xls', 'ods'):",
    "        return pd.read_excel(ruta, sheet_name=parte or 0)",
    "    if ext in ('sqlite', 'sqlite3', 'db', 'sql'):",
    "        con = sqlite3.connect(':memory:' if ext == 'sql' else ruta)",
    "        if ext == 'sql':",
    "            con.executescript(open(ruta, encoding='utf-8').read())",
    "        return pd.read_sql_query(f'SELECT * FROM \"{parte}\"', con)",
    "    if ext == 'jsonl' or ext == 'ndjson':",
    "        return pd.read_json(ruta, lines=True)",
    "    lectores = {'parquet': pd.read_parquet, 'json': pd.read_json, 'xml': pd.read_xml}",
    "    if ext == 'tsv':",
    "        return pd.read_csv(ruta, sep='\\t')",
    "    return lectores.get(ext, pd.read_csv)(ruta)",
    "",
    "",
    "def cargar_remoto(url, formato, ruta_json=''):",
    "    if formato != 'json':",
    "        return pd.read_csv(url, sep=None, engine='python')",
    "    with urllib.request.urlopen(url) as respuesta:",
    "        datos = json.load(respuesta)",
    "    for clave in filter(None, ruta_json.split('.')):",
    "        datos = datos[int(clave)] if isinstance(datos, list) else datos[clave]",
    "    if isinstance(datos, dict):",
    "        listas = [v for v in datos.values() if isinstance(v, list) and v and isinstance(v[0], dict)]",
    "        datos = listas[0] if listas and not ruta_json else [datos]",
    "    return pd.json_normalize(datos)",
    "",
]


def _text(value: Any) -> str:
    return " ".join(str(value).split())


def _indent(lines: List[str]) -> List[str]:
    return [f"    {line}" if line else "" for line in lines]


def _function(name: str, body: List[str], args: str = "df") -> List[str]:
    return [f"def {name}({args}):", *_indent(body), "    return df", ""]



def _import_line(path: str) -> Tuple[str, str]:
    module, name = path.rsplit(".", 1)
    return f"from {module} import {name}", name


def _matrix_lines(p: dict) -> List[str]:
    imports: List[str] = []
    scale = "X = datos.to_numpy(dtype=float)"
    if path := SCALERS[p["scaler"]].get("class"):
        line, name = _import_line(path)
        imports, scale = [line], f"X = {name}().fit_transform(datos)"
    return [
        *imports,
        f"datos = df[{p['columns']!r}].replace([np.inf, -np.inf], np.nan).dropna()",
        scale,
    ]


def _pca_call(components: int) -> str:
    return (f"PCA(n_components={components}, svd_solver={PCA_CONFIG['solver']!r}, "
            f"random_state={PCA_CONFIG['seed']})")


def _cluster_lines(p: dict) -> List[str]:
    line, name = _import_line(ALGORITHMS[p["algorithm"]]["class"])
    return [
        line,
        *_matrix_lines(p),
        f"etiquetas = {name}(**{p['params']!r}).fit_predict(X)",
        f"df[{p['column']!r}] = pd.Series(etiquetas, index=datos.index).astype('Int64')",
    ]


def _pca_lines(p: dict) -> List[str]:
    return [
        "from sklearn.decomposition import PCA",
        *_matrix_lines(p),
        f"componentes = {_pca_call(p['n_components'])}.fit_transform(X)",
        f"for i, nombre in enumerate({p['names']!r}):",
        "    df[nombre] = pd.Series(componentes[:, i], index=datos.index)",
    ]


def _clean_code(p: dict) -> List[str]:
    out: List[str] = []
    if spec := p.get("empty_as_null"):
        spec = spec if isinstance(spec, dict) else {}
        values = OPTIONS["clean"]["values"]
        tokens = [str(t).strip().lower() for t in spec.get("tokens", values["empty_tokens"])]
        columns = spec.get("columns", values["all_columns"])
        scope = "df.columns" if columns in (values["all_columns"], None) else repr(columns if isinstance(columns, list) else [columns])
        out += [
            f"for col in {scope}:",
            "    if col in df.columns:",
            f"        df[col] = df[col].mask(df[col].notna() & df[col].astype(str).str.strip().str.lower().isin({tokens!r}))",
        ]
        if spec.get("infer_numeric", values["infer_numeric"]):
            out += [
                "        convertida = pd.to_numeric(df[col], errors='coerce')",
                "        if not pd.api.types.is_numeric_dtype(df[col]) and df[col].notna().any() and convertida.notna().sum() == df[col].notna().sum():",
                "            df[col] = convertida",
            ]

    rules = p.get("replace_values", [])
    for rule in [rules] if isinstance(rules, dict) else rules:
        values = OPTIONS["clean"]["values"]
        column, find, replace = rule.get("column", values["all_columns"]), str(rule.get("find", "")).strip(), rule.get("replace")
        replace = None if replace in ("", None) else replace
        scope = "df.columns" if column == values["all_columns"] else repr([column])
        test = f"df[col].astype(str).str.strip().str.contains({find!r}, regex=False)" if rule.get("match") == "contains" else f"df[col].astype(str).str.strip() == {find!r}"
        target = "df[col].mask(mask)" if replace is None else f"df[col].astype(object).mask(mask, {replace!r})"
        out += [
            f"for col in {scope}:",
            "    if col in df.columns:",
            f"        mask = df[col].notna() & ({test})",
            f"        df[col] = {target}",
        ]

    if p.get("drop_duplicates"):
        out.append("df = df.drop_duplicates()")

    if dn := p.get("drop_nulls"):
        columns = dn.get("columns") if isinstance(dn, dict) else dn
        if columns == "all":
            out.append("df = df.dropna()")
        elif columns and isinstance(dn, dict):
            out.append(f"df = df.dropna(subset={columns!r})")

    fills = p.get("fill_nulls", [])
    for fill in [fills] if isinstance(fills, dict) else fills:
        col, method = fill.get("column"), fill.get("method", "value")
        if not col:
            continue
        values = OPTIONS["clean"]["values"]
        everywhere = col == values["all_columns"]
        scope = "df.columns" if everywhere else repr([col])
        series = "df[col]"
        guard = {
            "mean": "pd.api.types.is_numeric_dtype(df[col])",
            "median": "pd.api.types.is_numeric_dtype(df[col])",
            "mode": "df[col].notna().any()",
        }.get(method, "True")
        expr = {
            "mean": f"{series}.fillna({series}.mean())",
            "median": f"{series}.fillna({series}.median())",
            "mode": f"{series}.fillna({series}.mode().iloc[0])",
            "ffill": f"{series}.ffill()",
            "bfill": f"{series}.bfill()",
        }.get(method, f"{series}.fillna({fill.get('value', '')!r})")
        out += [f"for col in {scope}:", f"    if col in df.columns and {guard}:", f"        df[col] = {expr}"]
        if method == "value" and everywhere:
            out[-1] = f"        df[col] = {series}.fillna({fill.get('value', '')!r}) if not pd.api.types.is_numeric_dtype(df[col]) else {series}.fillna(pd.to_numeric({fill.get('value', '')!r}, errors='coerce'))"

    if cols := p.get("drop_columns"):
        out.append(f"df = df.drop(columns={cols!r}, errors='ignore')")
    if renames := p.get("rename_columns"):
        out.append(f"df = df.rename(columns={renames!r})")

    if fc := p.get("filter_rows"):
        col, op, val = fc.get("column"), fc.get("operator"), fc.get("value")
        if col and op in ("==", "!=", ">", "<", ">=", "<="):
            out += [f"if {col!r} in df.columns:", f"    df = df[df[{col!r}] {op} {val!r}]"]
        elif col and op == "contains":
            out += [
                f"if {col!r} in df.columns:",
                f"    df = df[df[{col!r}].astype(str).str.contains({str(val)!r}, na=False)]",
            ]

    convs = p.get("convert_dtype", [])
    for conv in [convs] if isinstance(convs, dict) else convs:
        col, dtype = conv.get("column"), conv.get("dtype")
        series = f"df[{col!r}]"
        expr = {
            "numeric": f"pd.to_numeric({series}, errors='coerce')",
            "datetime": f"pd.to_datetime({series}, errors='coerce')",
            "string": f"{series}.astype(str)",
            "category": f"{series}.astype('category')",
        }.get(dtype)
        if col and expr:
            out += [f"if {col!r} in df.columns:", f"    {series} = {expr}"]
    return out



def _transform_code(p: dict) -> List[str]:
    op = p.get("operation", "").strip()
    col = p.get("column")
    series = f"df[{col!r}]"

    if op == "cluster":
        return _cluster_lines(p)

    if op == "pca":
        return _pca_lines(p)

    if op == "groupby":
        agg = {c: f if isinstance(f, list) else [f] for c, f in p.get("agg", {}).items()}
        return [
            f"df = df.groupby({p.get('columns')!r}, as_index=False).agg({agg!r})",
            "df.columns = ['_'.join(filter(None, c)) if isinstance(c, tuple) else c for c in df.columns]",
        ]

    if op == "scale":
        formula = {
            "minmax": ["low, high = s.min(), s.max()",
                       "df[c] = (s - low) / (high - low) if high != low else 0.0"],
            "standard": ["df[c] = (s - s.mean()) / s.std() if s.std() != 0 else 0.0"],
            "robust": ["iqr = s.quantile(0.75) - s.quantile(0.25)",
                       "df[c] = (s - s.median()) / iqr if iqr != 0 else 0.0"],
        }.get(p.get("method", "minmax"), [])
        return [
            "numericas = df.select_dtypes(include='number').columns",
            f"for c in [c for c in {p.get('columns', [])!r} if c in numericas]:",
            *_indent(["s = df[c]", *formula]),
        ]

    if op == "encode":
        if p.get("method", "onehot") == "label":
            return [f"df[{f'{col}_encoded'!r}] = {series}.astype('category').cat.codes"]
        return [
            f"dummies = pd.get_dummies({series}, prefix={col!r}, dtype=int)",
            f"df = pd.concat([df.drop(columns=[{col!r}]), dummies], axis=1)",
        ]

    if op == "bin":
        target, bins, labels = f"df[{f'{col}_bin'!r}]", p.get("bins", 5), p.get("labels") or None
        call = (
            f"pd.cut({series}, bins={bins!r}, labels={labels!r})"
            if p.get("method", "cut") == "cut"
            else f"pd.qcut({series}, q={bins!r}, labels={labels!r}, duplicates='drop')"
        )
        return [f"{target} = {call}.astype(str)"]

    if op == "date_features":
        exprs = {
            "year": "dt.dt.year", "month": "dt.dt.month", "day": "dt.dt.day",
            "dayofweek": "dt.dt.dayofweek", "quarter": "dt.dt.quarter",
            "week": "dt.dt.isocalendar().week.astype('Int64').astype('float64')",
            "hour": "dt.dt.hour", "is_weekend": "(dt.dt.dayofweek >= 5).astype(int)",
        }
        feats = p.get("features", ["year", "month", "day", "dayofweek"])
        return [f"dt = pd.to_datetime({series}, errors='coerce')"] + [
            f"df[{f'{col}_{f}'!r}] = {exprs[f]}" for f in feats if f in exprs
        ]

    if op == "log_transform":
        base = p.get("base", "e")
        fn = {"10": "np.log10", "2": "np.log2"}.get(base, "np.log")
        suffix = {"10": "_log10", "2": "_log2"}.get(base, "_log")
        return [
            f"for c in {p.get('columns', [])!r}:",
            "    if c in df.columns and df[c].dtype in ['float64', 'int64', 'float32', 'int32']:",
            f"        df[c + {suffix!r}] = {fn}(df[c].clip(lower=1e-9))",
        ]

    if op == "rolling":
        window, agg = int(p.get("window", 7)), p.get("agg", "mean")
        name = f"{col}_roll{window}_{agg}"
        return [f"df[{name!r}] = {series}.rolling(window={window}).agg({agg!r})"]

    if op == "lag":
        periods = int(p.get("periods", 1))
        return [f"df[{f'{col}_lag{periods}'!r}] = {series}.shift({periods})"]

    if op == "remove_outliers":
        threshold = float(p.get("threshold", 1.5))
        if p.get("method", "iqr") == "iqr":
            return [
                f"q1, q3 = {series}.quantile(0.25), {series}.quantile(0.75)",
                f"margen = {threshold} * (q3 - q1)",
                f"df = df[({series} >= q1 - margen) & ({series} <= q3 + margen)]",
            ]
        return [f"df = df[np.abs(({series} - {series}.mean()) / {series}.std()) <= {threshold}]"]

    if op == "pivot":
        values = p.get("values")
        return [
            f"tabla = pd.pivot_table(df, index={p.get('index')!r}, columns={p.get('columns')!r},",
            f"                       values={values!r}, aggfunc={p.get('aggfunc', 'mean')!r}, fill_value=0)",
            f"tabla.columns = [f'{{{values!r}}}_{{c}}' for c in tabla.columns]",
            "df = tabla.reset_index()",
        ]
    return []



class _Script:
    def __init__(self) -> None:
        self.functions: List[str] = []
        self.count = 0

    def steps(self, steps: List[dict]) -> List[str]:
        out: List[str] = []
        for number, step in enumerate(steps, 1):
            params = step["params"]
            out.append(f"# Paso {number} ({_TITLES[step['type']]}): {_text(' '.join(step['log']))}")
            if step["type"] == "clean":
                out += _clean_code(params)
            elif step["type"] == "merge":
                args = ", ".join(f"{k}={v!r}" for k, v in params.items())
                out.append(f"df = df.merge({self.source(step['other'])}(), {args})")
            elif params.get("operation") == "concat":
                frames = ", ".join(f"{self.source(h)}()" for h in step.get("others", []))
                axis = int(params.get("axis", 0))
                out.append(f"df = pd.concat([df, {frames}], axis={axis}, ignore_index={axis == 0})")
            else:
                out += _transform_code(params)
        return out

    def source(self, history: dict) -> str:
        body = [f"df = {load_call(history)}", *self.steps(history["steps"])]
        self.count += 1
        name = f"preparar_origen_{self.count}"
        self.functions += _function(name, body, args="")
        return name


def load_call(history: dict) -> str:
    remote = history.get("remote")
    if remote:
        return f"cargar_remoto({history['source']!r}, {remote['format']!r}, {remote['json_path']!r})"
    if history.get("part"):
        return f"cargar({history['source']!r}, {history['part']!r})"
    return f"cargar({history['source']!r})"


def prep_block(history: dict) -> List[str]:
    script = _Script()
    steps = script.steps(history["steps"])
    return [
        *_HEADER,
        *script.functions,
        "# Ajusta la ruta de los archivos originales según tu entorno",
        f"df = {load_call(history)}",
        *steps,
        "",
    ]



def _suggest_clean(df: pd.DataFrame) -> Optional[dict]:
    numeric = set(df.select_dtypes(include="number").columns)
    fills = [
        {"column": c, "method": "median" if c in numeric else "mode"}
        for c in df.columns
        if df[c].isnull().any() and df[c].notna().any()
    ]
    return {"drop_duplicates": True, "fill_nulls": fills}


def _suggest_transform(df: pd.DataFrame) -> Optional[dict]:
    if numeric := df.select_dtypes(include="number").columns.tolist():
        return {"operation": "scale", "method": "standard", "columns": numeric}
    if columns := df.columns.tolist():
        return {"operation": "encode", "method": "label", "column": columns[0]}
    return None


def _merge_example(df: pd.DataFrame, dataset_id: str) -> List[str]:
    for meta in list_meta():
        shared = [c for c in meta["columns"] if c in df.columns]
        if meta["id"] == dataset_id or not shared:
            continue
        history = load_history(meta["id"])
        if not history.get("remote") and not is_readable(history["source"]):
            continue
        other = require_dataset(meta["id"])
        keys = [c for c in shared if df[c].dtype == other[c].dtype and other[c].is_unique]
        if not keys:
            continue
        script = _Script()
        name = script.source(history)
        return [
            *script.functions,
            *_function("ejemplo_combinacion", [f"df = df.merge({name}(), how='left', on={keys[0]!r})"]),
            "print(ejemplo_combinacion(df.copy()).head())",
            "",
        ]
    return ["# No hay otro dataset cargado con una columna clave compatible.", ""]


def _preparation_section(sec: str, df: pd.DataFrame, dataset_id: str, history: dict) -> dict:
    applied = [
        " ".join(s["log"]) for s in history["steps"]
        if s["type"] == sec or (sec == "merge" and s["params"].get("operation") == "concat")
    ]
    title = _TITLES[sec]
    header = f"# ── {title.upper()} ──"

    if applied:
        return {
            "title": title,
            "md": [f"- {_text(line)}\n" for line in applied],
            "code": [header, f"# {title} aplicada (código en la preparación de datos):",
                     *[f"#   {_text(line)}" for line in applied], ""],
        }

    note = f"{title}: no aplicada en este dataset. Código de ejemplo (no modifica df)."
    if sec == "merge":
        code = _merge_example(df, dataset_id)
    else:
        suggest, build = {
            "clean": (_suggest_clean, _clean_code),
            "transform": (_suggest_transform, _transform_code),
        }[sec]
        params = suggest(df)
        name = f"ejemplo_{sec}"
        code = [*_function(name, build(params)), f"print({name}(df.copy()).head())", ""] if params else []
    return {"title": title, "md": [f"> {note}\n"], "code": [header, f"# {note}", *code]}



def _suggest_training(df: pd.DataFrame, cv_folds: int = 5) -> Optional[dict]:
    if len(df) < cv_folds * 4:
        return None
    for target in reversed(df.columns.tolist()):
        unique = df[target].nunique()
        if unique < 2:
            continue
        numeric = pd.api.types.is_numeric_dtype(df[target])
        task = "regression" if numeric and unique > 20 else "classification"
        if task == "classification" and (unique > 20 or df[target].value_counts().min() < cv_folds):
            continue
        return {
            "target": target, "task": task, "models": None, "test_size": 0.2,
            "sample_size": None, "random_state": 42, "scale_features": True, "cv_folds": cv_folds,
        }
    return None


def _search_code(t: dict) -> List[str]:
    options = t.get("optimize")
    if not options or not options["grids"]:
        return []
    grid_search = options["method"] == "grid"
    search = "GridSearchCV" if grid_search else "RandomizedSearchCV"
    extra = "" if grid_search else f", random_state={t['random_state']}"
    space = "espacio" if grid_search else (
        f"espacio, n_iter=min({options['iterations']}, len(ParameterGrid(espacio)))"
    )
    cv, scoring = t["cv_folds"], options["scoring"]
    return [
        f"from sklearn.model_selection import ParameterGrid, {search}",
        "",
        f"espacios = {options['grids']!r}",
        "for nombre, espacio in espacios.items():",
        f"    busqueda = {search}(modelos[nombre], {space}, cv={cv}, scoring={scoring!r}, n_jobs=-1{extra})",
        "    busqueda.fit(X_train, y_train)",
        f"    base = cross_val_score(modelos[nombre], X_train, y_train, cv={cv}, scoring={scoring!r}).mean()",
        "    if not busqueda.best_score_ <= base:",
        "        modelos[nombre] = busqueda.best_estimator_",
        "        print(nombre, busqueda.best_params_)",
        "",
    ]


def _training_code(t: dict, index: int) -> List[str]:
    from routers.train import CLASSIFICATION_MODELS, LINEAR_MODELS, REGRESSION_MODELS, TREE_MODELS

    classification = t["task"] == "classification"
    registry = CLASSIFICATION_MODELS if classification else REGRESSION_MODELS
    chosen = {k: v for k, v in registry.items() if not t["models"] or k in t["models"]}
    target, seed = t["target"], t["random_state"]

    imports = [f"from {c['class'].rsplit('.', 1)[0]} import {c['class'].rsplit('.', 1)[1]}" for c in chosen.values()]
    models = [
        f"    {key!r}: {cfg['class'].rsplit('.', 1)[1]}(**{cfg['params']!r}),"
        for key, cfg in chosen.items()
    ]

    out = [
        "from sklearn.model_selection import cross_val_score, train_test_split",
        "from sklearn.preprocessing import LabelEncoder, StandardScaler",
        f"from sklearn.metrics import {'accuracy_score, f1_score' if classification else 'mean_absolute_error, mean_squared_error, r2_score'}",
        *imports,
        "",
        "data = df.copy()",
    ]
    if t["sample_size"]:
        out += [f"if {t['sample_size']} < len(data):",
                f"    data = data.sample(n={t['sample_size']}, random_state={seed})"]
    out += [
        f"data = data.dropna(subset=[{target!r}])",
        f"X = pd.get_dummies(data.drop(columns=[{target!r}]), drop_first=True).dropna(axis=1, how='all')",
        "X = X.fillna(X.median(numeric_only=True))",
        "X = X.drop(columns=X.columns[X.std() == 0])",
    ]
    if classification:
        out.append(f"y = LabelEncoder().fit_transform(data[{target!r}].astype(str))")
        stratify = "y if len(np.unique(y)) <= 20 else None"
    else:
        out.append(f"y = pd.to_numeric(data[{target!r}], errors='coerce').fillna(data[{target!r}].median()).values")
        stratify = "None"
    out += [
        "X_train, X_test, y_train, y_test = train_test_split(",
        f"    X.values, y, test_size={t['test_size']}, random_state={seed}, stratify={stratify})",
    ]
    if t["scale_features"]:
        out += ["scaler = StandardScaler()",
                "X_train = scaler.fit_transform(X_train)",
                "X_test = scaler.transform(X_test)"]

    metrics = (
        ["'accuracy': accuracy_score(y_test, pred),",
         "'f1': f1_score(y_test, pred, average='weighted', zero_division=0),"]
        if classification else
        ["'r2': r2_score(y_test, pred),",
         "'mae': mean_absolute_error(y_test, pred),",
         "'rmse': np.sqrt(mean_squared_error(y_test, pred)),"]
    )
    out += [
        "",
        "modelos = {", *models, "}",
        *_search_code(t),
        "resultados = {}",
        "for nombre, modelo in modelos.items():",
        "    try:",
        f"        cv = cross_val_score(modelo, X_train, y_train, cv={t['cv_folds']},",
        f"                             scoring={'accuracy' if classification else 'r2'!r})",
        "        pred = modelo.fit(X_train, y_train).predict(X_test)",
        "    except ValueError as error:",
        "        print(nombre, error)",
        "        continue",
        "    resultados[nombre] = {",
        *_indent(_indent(metrics)),
        "        'cv_mean': cv.mean(), 'cv_std': cv.std(),",
        "    }",
        "print(pd.DataFrame(resultados).T.round(4))",
    ]

    if shap := t.get("shap"):
        model_id = shap["model_id"]
        if model_id in TREE_MODELS:
            explainer = "shap.TreeExplainer(modelo)"
        elif model_id in LINEAR_MODELS:
            explainer = "shap.LinearExplainer(modelo, shap.maskers.Independent(X_test, max_samples=100))"
        else:
            method = "predict_proba" if classification else "predict"
            explainer = f"shap.KernelExplainer(modelo.{method}, shap.sample(X_test, min(50, len(X_test))))"
        if model_id in chosen:
            out += [
                "",
                "import shap",
                f"modelo = modelos[{model_id!r}]",
                f"explicador = {explainer}",
                f"np.random.seed({seed})",
                f"muestra = X_test[np.random.choice(len(X_test), min({shap['sample_size']}, len(X_test)), replace=False)]",
                "valores = explicador.shap_values(muestra)",
                "if isinstance(valores, list):",
                "    valores = valores[1] if len(valores) == 2 else np.mean(np.abs(valores), axis=0)",
                "elif valores.ndim == 3:",
                "    valores = valores[:, :, 1] if valores.shape[2] == 2 else np.abs(valores).mean(axis=2)",
                f"shap.summary_plot(valores, muestra, feature_names=X.columns.tolist(), max_display={shap['max_features']})",
            ]

    name = f"entrenar_{index}"
    return [f"def {name}(df):", *_indent(out), "", "", f"{name}(df)", ""]


def _training_section(df: pd.DataFrame, history: dict) -> dict:
    trainings = history["trainings"]
    header = "# ── ENTRENAMIENTO ──"
    md: List[str] = []
    code: List[str] = [header]

    if not trainings:
        note = "Entrenamiento: no aplicado en este dataset. Código de ejemplo sin resultados previos."
        md, code = [f"> {note}\n"], [header, f"# {note}"]
        if suggestion := _suggest_training(df):
            trainings = [suggestion]

    for index, t in enumerate(trainings, 1):
        rows = [
            (r["label"], {k: v for k, v in r.items() if k != "label" and v is not None})
            for r in t.get("results", [])
        ]
        if rows:
            names = list(rows[0][1])
            md += [f"\n**Objetivo:** {_text(t['target'])} ({t['task']})\n\n",
                   f"| Modelo | {' | '.join(names)} |\n", "|---" * (len(names) + 1) + "|\n"]
            md += [f"| {label} | {' | '.join(str(m.get(n, 'N/A')) for n in names)} |\n" for label, m in rows]
            code += [f"# Objetivo: {_text(t['target'])} ({t['task']})"]
            code += [f"#   {label}: {_text(m)}" for label, m in rows]
        if shap := t.get("shap"):
            top = ", ".join(f"{_text(i['feature'])} {i['importance_pct']}%" for i in shap["importance"])
            md.append(f"\n**Importancia SHAP ({shap['model_id']}):** {top}\n")
            code.append(f"# Importancia SHAP ({shap['model_id']}): {top}")
        code += _training_code(t, index)

    return {"title": _TITLES["train"], "md": md, "code": code}



def _suggest_cluster(df: pd.DataFrame) -> List[dict]:
    columns = df.select_dtypes(include="number").columns.tolist()[: CLUSTER["suggest_columns"]]
    complete = df[columns].replace([np.inf, -np.inf], np.nan).dropna()
    if len(columns) < CLUSTER["min_columns"] or len(complete) < CLUSTER["min_rows"]:
        return []
    algorithm = next(iter(ALGORITHMS))
    common = {"columns": columns, "scaler": CLUSTER["default_scaler"], "results": None}
    fitted = min(len(columns), PCA_CONFIG["max_components"], len(complete))
    components = min(PCA_CONFIG["default_components"], fitted)
    return [
        {"kind": "cluster", "algorithm": algorithm, "params": default_params(algorithm),
         "column": unique_name(CLUSTER["label_column"], df.columns), **common},
        {"kind": "pca", "n_components": components, "fitted": fitted,
         "names": [f"{PCA_CONFIG['prefix']}{i}" for i in range(1, components + 1)], **common},
    ]


def _cluster_run_code(run: dict, index: int) -> List[str]:
    label = ALGORITHMS[run["algorithm"]]["label"] if run["kind"] == "cluster" else "PCA"
    title = f"{label}: {', '.join(run['columns'][:4])}{'...' if len(run['columns']) > 4 else ''}"
    plot = [
        "fig, ax = plt.subplots(figsize=(8, 5))",
        "ax.set_xlabel('Componente 1')",
        "ax.set_ylabel('Componente 2')",
        f"ax.set_title({title!r})",
        "plt.tight_layout()",
        "plt.show()",
    ]
    if run["kind"] == "cluster":
        name = f"agrupar_{index}"
        body = [
            "from sklearn.decomposition import PCA",
            "from sklearn.metrics import silhouette_score",
            *_cluster_lines(run),
            "mascara = etiquetas != -1",
            "if len(np.unique(etiquetas[mascara])) > 1:",
            f"    print('Silhouette:', round(silhouette_score(X[mascara], etiquetas[mascara], "
            f"sample_size={CLUSTER['silhouette_sample']}, random_state={CLUSTER['seed']}), 4))",
            f"print(df[{run['column']!r}].value_counts(dropna=False).sort_index())",
            f"plano = {_pca_call(2)}.fit_transform(X)",
            plot[0],
            "ax.scatter(plano[:, 0], plano[:, 1], c=etiquetas, cmap='tab10', s=12, alpha=0.7)",
            *plot[1:],
        ]
    else:
        name = f"pca_{index}"
        body = [
            "from sklearn.decomposition import PCA",
            *_matrix_lines(run),
            f"modelo = {_pca_call(run['fitted'])}.fit(X)",
            "componentes = [f'PC{i}' for i in range(1, modelo.n_components_ + 1)]",
            "print(pd.DataFrame({'varianza': modelo.explained_variance_ratio_,",
            "                    'acumulada': np.cumsum(modelo.explained_variance_ratio_)},",
            "                   index=componentes).round(4))",
            f"print(pd.DataFrame(modelo.components_[:{run['n_components']}].T, "
            f"index={run['columns']!r}, columns={run['names']!r}).round(3))",
            "plano = modelo.transform(X)",
            plot[0],
            "ax.scatter(plano[:, 0], plano[:, 1], s=12, alpha=0.7)",
            *plot[1:],
        ]
    return [*_function(name, body), f"resultado = {name}(df.copy())", ""]


def _cluster_summary(run: dict) -> str:
    columns, results = ", ".join(run["columns"]), run.get("results")
    if run["kind"] == "cluster":
        text = f"{ALGORITHMS[run['algorithm']]['label']} sobre {columns} (escalado {run['scaler']})"
        if results:
            silhouette = results["silhouette"] if results["silhouette"] is not None else "N/A"
            text += f": {results['clusters']} grupos, {results['noise']} filas de ruido, silhouette {silhouette}"
        return text
    text = f"PCA sobre {columns} (escalado {run['scaler']}), {run['n_components']} componentes"
    if results:
        text += f": explican {results['cumulative'][run['n_components'] - 1] * 100:.1f}% de la varianza"
    return text


def _cluster_section(df: pd.DataFrame, history: dict) -> dict:
    runs = history.get("clusterings", [])
    header = "# ── CLUSTERING Y PCA ──"
    md: List[str] = []
    code: List[str] = [header]

    if not runs:
        note = "Clustering y PCA: no aplicado en este dataset. Código de ejemplo sin resultados previos."
        md, code = [f"> {note}\n"], [header, f"# {note}"]
        runs = _suggest_cluster(df)

    for index, run in enumerate(runs, 1):
        summary = _text(_cluster_summary(run))
        md.append(f"- {summary}\n")
        code += [f"# {summary}", *_cluster_run_code(run, index)]
    return {"title": _TITLES["cluster"], "md": md, "code": code}


_CHART_LABELS = {chart["id"]: chart["label"] for chart in OPTIONS["charts"]}


def _chart_columns(chart: dict) -> List[str]:
    kind = chart["type"]
    if kind in ("bar", "pie", "treemap", "funnel"):
        return [chart.get("category")]
    if kind == "scatter":
        return [chart.get("x"), chart.get("y")]
    if kind in ("line", "histogram"):
        return [chart.get("x")]
    return []


def _chart_code(chart: dict) -> List[str]:
    kind, x, y = chart["type"], chart.get("x"), chart.get("y")
    title = " - ".join([_CHART_LABELS[kind], *_chart_columns(chart)])
    top = f"datos = df[{chart.get('category')!r}].value_counts().head(10)"
    numeric = "numericas = df.select_dtypes(include='number')"
    axes = ["fig, ax = plt.subplots(figsize=(8, 5))"]
    body = {
        "bar": [top, *axes, "datos.plot(kind='bar', ax=ax)"],
        "pie": [top, *axes, "ax.pie(datos, labels=datos.index, autopct='%1.1f%%', wedgeprops={'width': 0.45})"],
        "line": [*axes, f"cuentas, bordes = np.histogram(df[{x!r}].dropna(), bins=20)",
                 "ax.plot((bordes[:-1] + bordes[1:]) / 2, cuentas, marker='o')",
                 "ax.fill_between((bordes[:-1] + bordes[1:]) / 2, cuentas, alpha=0.2)"],
        "histogram": [*axes, f"ax.hist(df[{x!r}].dropna(), bins=20, edgecolor='white')"],
        "scatter": [*axes, f"ax.scatter(df[{x!r}], df[{y!r}], s=12, alpha=0.6)",
                    f"ax.set_xlabel({x!r})", f"ax.set_ylabel({y!r})"],
        "box": [numeric, *axes, "numericas.iloc[:, :8].boxplot(ax=ax, rot=30)"],
        "heatmap": [numeric, "corr = numericas.corr()", *axes,
                    "im = ax.imshow(corr, cmap='coolwarm', vmin=-1, vmax=1, aspect='auto')",
                    "ax.set_xticks(range(len(corr)), corr.columns, rotation=45, ha='right')",
                    "ax.set_yticks(range(len(corr)), corr.columns)",
                    "fig.colorbar(im, ax=ax)"],
        "treemap": [top, *axes, "inicio = 0",
                    "for i, (nombre, valor) in enumerate(datos.items()):",
                    "    ancho = valor / datos.sum()",
                    "    ax.add_patch(plt.Rectangle((inicio, 0), ancho, 1, color=f'C{i}'))",
                    "    ax.text(inicio + ancho / 2, 0.5, f'{nombre}\\n{valor}', ha='center', va='center', rotation=90)",
                    "    inicio += ancho",
                    "ax.axis('off')"],
        "funnel": [top + ".head(8)", *axes,
                   "ax.barh(datos.index.astype(str), datos.values, left=-datos.values / 2)",
                   "ax.invert_yaxis()",
                   "ax.set_xticks([])"],
        "radar": [numeric + ".iloc[:, :7]",
                  "valores = (numericas.mean() / numericas.max().replace(0, 1)).tolist()",
                  "angulos = np.linspace(0, 2 * np.pi, len(valores), endpoint=False).tolist()",
                  "fig, ax = plt.subplots(figsize=(6, 6), subplot_kw={'polar': True})",
                  "ax.plot(angulos + angulos[:1], valores + valores[:1])",
                  "ax.fill(angulos, valores, alpha=0.25)",
                  "ax.set_xticks(angulos, numericas.columns)"],
    }[kind]
    return [*body, f"ax.set_title({title!r})", "plt.tight_layout()", "plt.show()", ""]


def _suggest_charts(df: pd.DataFrame) -> List[dict]:
    numeric = df.select_dtypes(include="number").columns.tolist()
    categorical = df.select_dtypes(include=["object", "category"]).columns.tolist()
    charts = []
    if categorical:
        charts.append({"type": "bar", "category": categorical[0]})
    if numeric:
        charts.append({"type": "histogram", "x": numeric[0]})
    if len(numeric) > 1:
        charts += [{"type": "scatter", "x": numeric[0], "y": numeric[1]}, {"type": "heatmap"}]
    return charts


def _chart_section(df: pd.DataFrame, charts: List[dict]) -> dict:
    valid = [
        c for c in charts
        if c.get("type") in _CHART_LABELS and all(col in df.columns for col in _chart_columns(c))
    ]
    note = "" if valid else "Gráficos: no se generó ninguno. Gráficos sugeridos según las columnas."
    selected = valid or _suggest_charts(df)
    names = [" - ".join([_CHART_LABELS[c["type"]], *_chart_columns(c)]) for c in selected]
    return {
        "title": _TITLES["chart"],
        "md": ([f"> {note}\n\n"] if note else []) + [f"- {_text(n)}\n" for n in names],
        "code": ["# ── GRÁFICOS ──", *([f"# {note}"] if note else []),
                 *[line for c in selected for line in _chart_code(c)]],
    }


def pipeline_blocks(df: pd.DataFrame, dataset_id: str, history: dict,
                    sections: List[str], charts: List[dict]) -> Dict[str, dict]:
    builders = {
        "clean": lambda: _preparation_section("clean", df, dataset_id, history),
        "transform": lambda: _preparation_section("transform", df, dataset_id, history),
        "merge": lambda: _preparation_section("merge", df, dataset_id, history),
        "train": lambda: _training_section(df, history),
        "cluster": lambda: _cluster_section(df, history),
        "chart": lambda: _chart_section(df, charts),
    }
    return {sec: build() for sec, build in builders.items() if sec in sections}

import csv
import math
import os
from datetime import datetime
import numpy as np
from flask import Flask, render_template, request, jsonify

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TABLE_DIR = os.path.join(BASE_DIR, "tables")

TABLES_BY_GENDER = {
    "Мужской": {
        "height": [
            ("lhfa_boys_0 to 2 years_zscores.csv",  0,  24,  "0–2 года"),
            ("lhfa_boys_2 to 5 years_zscores.csv", 24,  60,  "2–5 лет"),
            ("hfa_boys_z_WHO 2007_exp.csv",        60, 228,  "5–19 лет"),
        ],
        "bmi": [
            ("bmi_boys_0 to 2 years_zscores.csv",  0,  24,  "0–2 года"),
            ("bmi_boys_2 to 5 years_zscores.csv", 24,  60,  "2–5 лет"),
            ("bmi-boys-z-who-5-19-exp.csv",        60, 228,  "5–19 лет"),
        ],
    },
    "Женский": {
        "height": [
            ("lhfa_girls_0 to 2 years_zscores.csv",  0,  24,  "0–2 года"),
            ("lhfa_girls_2 to 5 years_zscores.csv", 24,  60,  "2–5 лет"),
            ("hfa_girls_z_WHO 2007_exp.csv",        60, 228,  "5–19 лет"),
        ],
        "bmi": [
            ("bmi_girls_0 to 2 years_zscores.csv",  0,  24,  "0–2 года"),
            ("bmi_girls_2 to 5 years_zscores.csv", 24,  60,  "2–5 лет"),
            ("bmi-girls-z-who-5-19-exp.csv",        60, 228,  "5–19 лет"),
        ],
    },
}

GENDER_TITLE = {"Мужской": "мальчиков", "Женский": "девочек"}
METRIC_LABELS = {"height": "Рост", "bmi": "ИМТ"}
METRIC_UNIT = {"height": "см", "bmi": "кг/м²"}
DAYS_PER_MONTH = 30.4375

Z_PERCENTILES = {
    1: -2.326347874, 3: -1.880793608, 5: -1.644853627, 10: -1.281551566,
    15: -1.036433389, 25: -0.674489750, 50: 0.0, 75: 0.674489750,
    85: 1.036433389, 90: 1.281551566, 95: 1.644853627, 97: 1.880793608,
    99: 2.326347874,
}


def parse_num(x: str) -> float:
    return float(x.replace(",", ".").strip())


def load_z_table(path):
    months, Ls, Ms, Ss = [], [], [], []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        reader.fieldnames = [n.strip() for n in reader.fieldnames]
        for row in reader:
            months.append(float(row["Month"]))
            Ls.append(parse_num(row["L"]))
            Ms.append(parse_num(row["M"]))
            Ss.append(parse_num(row["S"]))
    return np.array(months), np.array(Ls), np.array(Ms), np.array(Ss)


def _load_metric_tables(specs):
    tables = []
    for i, (path, lo, hi, label) in enumerate(specs):
        full = os.path.join(TABLE_DIR, path)
        months, Ls, Ms, Ss = load_z_table(full)
        if i == 0:
            mask = months <= 23
        elif i == 1:
            mask = (months >= 24) & (months <= 60)
        else:
            mask = months > 60
        tables.append({
            "path": path, "label": label, "lo": lo, "hi": hi,
            "months": months[mask],
            "Ls": Ls[mask], "Ms": Ms[mask], "Ss": Ss[mask],
        })
    return tables


def load_all_tables():
    return {
        gender: {m: _load_metric_tables(specs) for m, specs in metrics.items()}
        for gender, metrics in TABLES_BY_GENDER.items()
    }


def pick_table(tables, age_months):
    for t in tables:
        if t["lo"] <= age_months <= t["hi"]:
            return t
    return None


def who_z_score(value, age_months, months, Ls, Ms, Ss):
    L = float(np.interp(age_months, months, Ls))
    M = float(np.interp(age_months, months, Ms))
    S = float(np.interp(age_months, months, Ss))
    if abs(L) < 1e-12:
        z = math.log(value / M) / S
    else:
        z = ((value / M) ** L - 1) / (L * S)
    return z, L, M, S


def z_to_percentile(z):
    return 100 * 0.5 * (1 + math.erf(z / math.sqrt(2)))


def value_for_z(z, L, M, S):
    if abs(L) < 1e-12:
        return M * math.exp(S * z)
    return M * ((1 + L * S * z) ** (1 / L))


def interpret_height(z):
    if z < -2:   return "Очень низкий рост (низкорослость)", "bad"
    if z < -1.1: return "Низкий рост", "warn"
    if z < -0.5: return "Рост ниже среднего", "ok"
    if z <= 0.5: return "Средний рост", "ok"
    if z <= 1.1: return "Рост выше среднего", "ok"
    if z <= 1.99:return "Рост высокий", "warn"
    return "Очень высокий рост (высокорослость)", "bad"


def recommendation_height(z):
    if z < -2:    return "Необходима консультация детского эндокринолога"
    if z < -0.5:  return "Наблюдение врачом-педиатром, возможно направление к детскому эндокринологу"
    if z <= 1.1:  return "Наблюдение врачом-педиатром"
    if z <= 1.99: return "Наблюдение врачом-педиатром, возможно направление к детскому эндокринологу"
    return "Необходима консультация детского эндокринолога"


def interpret_bmi(z):
    if z < -2:    return "Дефицит массы тела тяжелой степени", "bad"
    elif z < -1:  return "Дефицит массы тела умеренной степени", "warn"
    elif z < -0.5:return "Дефицит массы тела легкой степени", "warn"
    elif z <= 0.5:return "Средний вес", "ok"
    elif z <= 1.1:return "Избыток массы тела легкой степени", "warn"
    elif z < 2:   return "Избыток массы тела умеренной степени", "warn"
    elif z < 2.5: return "Ожирение I степени", "bad"
    elif z < 3:   return "Ожирение II степени", "bad"
    elif z < 3.9: return "Ожирение III степени", "bad"
    else:         return "Ожирение IV степени", "bad"


def recommendation_bmi(z):
    if z < -0.5: return "Необходима консультация детского эндокринолога"
    elif z <= 0.5:return "Наблюдение врачом-педиатром"
    elif z < 2:  return "Наблюдение врачом-педиатром, возможно направление к детскому эндокринологу"
    return "Необходима консультация детского эндокринолога"


def parse_date(s):
    s = s.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError("bad date")


app = Flask(__name__)
TABLES = load_all_tables()


def build_curves(table):
    xs = (table["months"] / 12).tolist()
    Ls, Ms, Ss = table["Ls"], table["Ms"], table["Ss"]

    def curve(zv):
        return [float(value_for_z(zv, L, M, S)) for L, M, S in zip(Ls, Ms, Ss)]

    curves = {str(p): curve(z) for p, z in Z_PERCENTILES.items() if p != 50}
    curves["50"] = [float(m) for m in Ms]
    return xs, curves


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/calculate", methods=["POST"])
def api_calculate():
    data = request.get_json(force=True)

    gender = data.get("gender", "Мужской")
    dob_str = data.get("dob", "")
    meas_str = data.get("meas", "")
    height_raw = str(data.get("height", "")).replace(",", ".").strip()
    weight_raw = str(data.get("weight", "")).replace(",", ".").strip()
    metric = data.get("metric", "height")

    # --- даты ---
    try:
        dob = parse_date(dob_str)
        meas = parse_date(meas_str)
    except ValueError:
        return jsonify({"error": "Дата должна быть в формате ДД.ММ.ГГГГ"}), 400
    if meas < dob:
        return jsonify({"error": "Дата измерения раньше даты рождения"}), 400

    age_months = (meas - dob).days / DAYS_PER_MONTH

    # --- рост/вес ---
    if not height_raw or not weight_raw:
        return jsonify({"error": "Введите рост и вес"}), 400
    try:
        height = float(height_raw)
        weight = float(weight_raw)
    except ValueError:
        return jsonify({"error": "Рост и вес должны быть числами"}), 400
    if height <= 0 or weight <= 0:
        return jsonify({"error": "Рост и вес должны быть положительными"}), 400

    bmi = weight / (height / 100) ** 2

    tables = TABLES[gender]
    table_h = pick_table(tables["height"], age_months)
    table_b = pick_table(tables["bmi"], age_months)
    if not table_h or not table_b:
        return jsonify({"error": "Возраст вне таблиц (0–19 лет)"}), 400

    z_h, _, M_h, _ = who_z_score(height, age_months,
                                 table_h["months"], table_h["Ls"], table_h["Ms"], table_h["Ss"])
    z_b, _, M_b, _ = who_z_score(bmi, age_months,
                                 table_b["months"], table_b["Ls"], table_b["Ms"], table_b["Ss"])
    pct_h = z_to_percentile(z_h)
    pct_b = z_to_percentile(z_b)

    text_h, lvl_h = interpret_height(z_h)
    text_b, lvl_b = interpret_bmi(z_b)

    # --- кривые для выбранной метрики ---
    table = table_h if metric == "height" else table_b
    xs, curves = build_curves(table)

    x_pt = age_months / 12
    y_pt = height if metric == "height" else bmi
    z_pt = z_h if metric == "height" else z_b
    pct_pt = pct_h if metric == "height" else pct_b

    overall_ok = abs(z_h) <= 2 and abs(z_b) <= 2

    return jsonify({
        "age_months": age_months,
        "age_years": age_months / 12,
        "height": height,
        "weight": weight,
        "bmi": bmi,

        "z_h": z_h, "pct_h": pct_h, "M_h": M_h,
        "text_h": text_h, "lvl_h": lvl_h,
        "rec_h": recommendation_height(z_h),

        "z_b": z_b, "pct_b": pct_b, "M_b": M_b,
        "text_b": text_b, "lvl_b": lvl_b,
        "rec_b": recommendation_bmi(z_b),

        "overall_ok": overall_ok,

        "chart": {
            "metric": metric,
            "metric_label": METRIC_LABELS[metric],
            "metric_unit": METRIC_UNIT[metric],
            "gender_title": GENDER_TITLE[gender],
            "x": xs,
            "curves": curves,
            "point": {"x": x_pt, "y": y_pt, "z": z_pt, "pct": pct_pt},
        },
    })


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
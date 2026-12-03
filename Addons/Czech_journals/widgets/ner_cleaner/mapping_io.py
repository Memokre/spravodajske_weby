import json
from Addons.Czech_journals.utils import database


def save_rules_to_json(path, mapping_rules):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(mapping_rules, f, ensure_ascii=False, indent=2)


def load_and_merge_json_rules(path, target_rules):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    for main_ent, rules in data.items():
        if isinstance(rules, list):
            rules = {"variants": rules, "ignore": False, "override": "Original", "auto_run": True}
        if main_ent not in target_rules:
            target_rules[main_ent] = {"variants": [], "ignore": False, "override": "Original", "auto_run": True}

        target_rules[main_ent]["ignore"] = rules.get("ignore", False)
        target_rules[main_ent]["override"] = rules.get("override", "Original")
        target_rules[main_ent]["auto_run"] = rules.get("auto_run", True)

        for v in rules.get("variants", []):
            if v not in target_rules[main_ent]["variants"]:
                target_rules[main_ent]["variants"].append(v)


def load_and_merge_db_rules(target_rules):
    db_rules = database.get_ner_cleaner_rules()
    if not db_rules:
        return 0

    count = 0
    for main_ent, data in db_rules.items():
        if isinstance(data, list):
            data = {"variants": data, "ignore": False, "override": "Original", "auto_run": True}
        if main_ent not in target_rules:
            target_rules[main_ent] = data
            count += 1
        else:
            curr_vars = target_rules[main_ent].get("variants", [])
            merged = list(dict.fromkeys(curr_vars + data.get("variants", [])))
            target_rules[main_ent]["variants"] = merged
            target_rules[main_ent]["ignore"] = data.get("ignore", target_rules[main_ent].get("ignore", False))
            target_rules[main_ent]["override"] = data.get("override", target_rules[main_ent].get("override", "Original"))
            target_rules[main_ent]["auto_run"] = data.get("auto_run", True)
            count += 1
    return count

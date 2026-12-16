import json
from Addons.Czech_journals.utils import database


def save_rules_to_json(path, mapping_rules):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(mapping_rules, f, ensure_ascii=False, indent=2)


def read_json_rules(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def merge_rules_dict(incoming_rules, target_rules, selected_keys=None):
    allowed = set(selected_keys) if selected_keys is not None else None
    count = 0
    for main_ent, rules in incoming_rules.items():
        if allowed is not None and main_ent not in allowed:
            continue
        if isinstance(rules, list):
            rules = {"variants": rules, "ignore": False, "override": "Original", "auto_run": True}
        if main_ent not in target_rules:
            target_rules[main_ent] = {"variants": [], "ignore": False, "override": "Original", "auto_run": True}

        target_rules[main_ent]["ignore"] = rules.get("ignore", target_rules[main_ent].get("ignore", False))
        target_rules[main_ent]["override"] = rules.get("override", target_rules[main_ent].get("override", "Original"))
        target_rules[main_ent]["auto_run"] = rules.get("auto_run", True)

        curr_vars = target_rules[main_ent].get("variants", [])
        target_rules[main_ent]["variants"] = list(dict.fromkeys(curr_vars + list(rules.get("variants", []))))
        count += 1
    return count


def load_and_merge_json_rules(path, target_rules, selected_keys=None):
    data = read_json_rules(path)
    return merge_rules_dict(data, target_rules, selected_keys=selected_keys)


def load_and_merge_db_rules(target_rules, selected_keys=None):
    db_rules = database.get_ner_cleaner_rules()
    if not db_rules:
        return 0
    return merge_rules_dict(db_rules, target_rules, selected_keys=selected_keys)

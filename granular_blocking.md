# Granular Blocking: Excluding Specific Paths

## Concept
In addition to selecting which paths to scrape, researchers need a way to explicitly **block** certain sections of a news portal that might contain non-news content (e.g., `/video/`, `/reklama/`, `/diskuze/`, `/premium/`) or sections that are known to have broken layouts.

## Proposed Implementation

### 1. Storage Logic
Add a `blocked_path_prefixes` key to the domain configuration in `site_knowledge.json`.
```json
"aktualne.cz": {
    "allowed_path_prefixes": ["/zpravy/"],
    "blocked_path_prefixes": ["/zpravy/finance/", "/zpravy/video/"]
}
```

### 2. UI Integration

#### Step 2 (Tree Selection)
- Enhance the `QTreeWidget` to support three states or a "Block" checkbox.
- Alternatively, right-click a branch to "Mark as Blocked" (highlighting it in Red).

#### Step 8 (Final Review Gallery)
- Add a **"Block this Path"** button to each card.
- If a user sees a card with junk data or ads, they click "Block", and that specific path prefix is added to the blacklist immediately.

### 3. Orchestrator Enforcement
Update the `is_link_valid` function to prioritize the blacklist:
1. If `url.path` starts with any entry in `blocked_path_prefixes` -> **INVALID**.
2. Else if `url.path` starts with any entry in `allowed_path_prefixes` -> **VALID**.
3. Else -> **INVALID**.

## Technical Steps
- **Orchestrator:** Update `is_link_valid` and `update_site_data` to support the new list.
- **Gallery UI:** Add "Block" button to `StepGallery` cards.
- **Visual Feedback:** In Step 2, show blocked branches with a "Strikethrough" or Red background.

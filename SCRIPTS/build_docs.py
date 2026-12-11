import os
import re
import ast
import glob
import shutil
from pathlib import Path
from markdown_it import MarkdownIt

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOC_DIR = os.path.join(BASE_DIR, "doc")
WIDGETS_DIR = os.path.join(BASE_DIR, "Addons", "Czech_journals", "widgets")
BUILD_DIR = os.path.join(DOC_DIR, "_build", "html")
TEMPLATES_DIR = os.path.join(DOC_DIR, "_templates")
STATIC_SRC_DIR = os.path.join(DOC_DIR, "_static")
STATIC_DEST_DIR = os.path.join(BUILD_DIR, "_static")
IMAGES_SRC_DIR = os.path.join(DOC_DIR, "images")
ICONS_SRC_DIR = os.path.join(WIDGETS_DIR, "icons")
ICONS_DEST_DIR = os.path.join(STATIC_DEST_DIR, "icons")

md_parser = MarkdownIt("commonmark").enable("table").enable("strikethrough")

def extract_widget_info_from_py(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())
    info = {
        "name": "",
        "description": "",
        "category": "Czech Journals",
        "icon": "",
        "priority": 100,
        "help": "",
        "class_name": ""
    }
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            has_name = False
            for item in node.body:
                if isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            val = item.value
                            if target.id == "name" and isinstance(val, ast.Constant):
                                info["name"] = val.value
                                has_name = True
                            elif target.id == "description" and isinstance(val, ast.Constant):
                                info["description"] = val.value
                            elif target.id == "category" and isinstance(val, ast.Constant):
                                info["category"] = val.value
                            elif target.id == "icon" and isinstance(val, ast.Constant):
                                info["icon"] = val.value
                            elif target.id == "priority" and isinstance(val, ast.Constant):
                                info["priority"] = val.value
                            elif target.id == "help" and isinstance(val, ast.Constant):
                                info["help"] = val.value
            if has_name:
                info["class_name"] = node.name
                break
    return info

def discover_widgets():
    py_files = glob.glob(os.path.join(WIDGETS_DIR, "ow_*.py"))
    widgets_by_slug = {}
    for py_file in py_files:
        info = extract_widget_info_from_py(py_file)
        if not info["name"]:
            continue
        base_name = os.path.basename(py_file)
        slug = base_name.replace("ow_", "").replace(".py", "")
        if slug == "topic_network":
            slug = "relationship_explorer"
        if info["help"] and info["help"].startswith("widgets/"):
            slug = info["help"].split("widgets/")[1]
        icon_name = os.path.basename(info["icon"]) if info["icon"] else f"{slug}.svg"
        info["slug"] = slug
        info["icon_name"] = icon_name
        info["py_file"] = py_file
        widgets_by_slug[slug] = info
    return widgets_by_slug

def parse_signals_from_md(md_text):
    inputs = []
    outputs = []
    signals_match = re.search(r'Signals\s*\n-+\s*\n(.*?)(?=\n[A-Z][a-zA-Z0-9\s]+\n-+|\Z)', md_text, re.DOTALL)
    if not signals_match:
        return inputs, outputs
    block = signals_match.group(1)
    in_section = None
    for line in block.splitlines():
        line_clean = line.strip()
        if "**Inputs**:" in line_clean:
            in_section = "in"
            continue
        if "**Outputs**:" in line_clean:
            in_section = "out"
            continue
        if line_clean.startswith("-") and in_section:
            item = line_clean.lstrip("-").strip()
            if "(None)" in item or item.lower() == "none":
                continue
            name_match = re.search(r'\*\*([^*]+)\*\*', item)
            sig_name = name_match.group(1) if name_match else item
            sig_desc = item.replace(f"**{sig_name}**:", "").strip() if name_match else ""
            sig_tuple = (sig_name, sig_desc)
            if in_section == "in":
                inputs.append(sig_tuple)
            else:
                outputs.append(sig_tuple)
    return inputs, outputs

def enhance_images_in_html(html_text):
    pattern = r'<p><img\s+src="([^"]+)"\s+alt="([^"]*)"\s*\/?></p>'
    def replace_img(match):
        src = match.group(1)
        alt = match.group(2)
        caption_html = f'<figcaption>{alt}</figcaption>' if alt else ''
        return (
            f'<figure class="doc-figure">'
            f'<div class="doc-image-wrapper">'
            f'<img src="{src}" alt="{alt}">'
            f'</div>'
            f'{caption_html}'
            f'</figure>'
        )
    return re.sub(pattern, replace_img, html_text)

WIDGET_DEPENDENCIES = {
    "news_scraper": {
        "mandatory": [],
        "recommended": []
    },
    "db_data_exporter": {
        "mandatory": [],
        "recommended": []
    },
    "corpus_cleaner": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": []
    },
    "lemmatizer": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["Corpus Cleaner"]
    },
    "ner_labeler": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["Corpus Cleaner"]
    },
    "ner_cleaner": {
        "mandatory": ["NER Labeler"],
        "recommended": []
    },
    "entity_filter": {
        "mandatory": ["NER Labeler"],
        "recommended": ["NER Cleaner"]
    },
    "sentiment_labeler": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["Corpus Cleaner"]
    },
    "sentiment_filter": {
        "mandatory": ["Sentiment Labeler"],
        "recommended": []
    },
    "entity_sentiment_labeler": {
        "mandatory": ["NER Labeler"],
        "recommended": ["NER Cleaner"]
    },
    "topicm_labeler": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["Lemmatizer", "Corpus Cleaner"]
    },
    "topic_filter": {
        "mandatory": ["Topic Map Labeler"],
        "recommended": []
    },
    "topic_insights": {
        "mandatory": ["Topic Map Labeler"],
        "recommended": []
    },
    "relationship_explorer": {
        "mandatory": ["NER Labeler"],
        "recommended": ["Topic Map Labeler", "NER Cleaner"]
    },
    "relationship_visualizer": {
        "mandatory": ["Relationship Explorer"],
        "recommended": []
    },
    "corpus_attribute_extractor": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["NER Labeler", "Topic Map Labeler", "Sentiment Labeler"]
    },
    "universal_matrix": {
        "mandatory": ["Topic Map Labeler"],
        "recommended": ["NER Labeler"]
    },
    "universal_distribution_diagram": {
        "mandatory": ["Topic Map Labeler", "Sentiment Labeler"],
        "recommended": []
    },
    "universal_overtime_graph": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["Topic Map Labeler", "Sentiment Labeler"]
    },
    "article_similarity": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["Topic Map Labeler", "NER Labeler"]
    },
    "dynamic_themes": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["Article Similarity", "Lemmatizer", "Corpus Cleaner"]
    },
    "dynamic_theme_filter": {
        "mandatory": ["Dynamic Themes"],
        "recommended": []
    },
    "article_insights": {
        "mandatory": ["News Scraper", "DB Data Exporter"],
        "recommended": ["NER Labeler", "Sentiment Labeler", "Topic Map Labeler"]
    }
}

def build_signals_html(signals_list, signal_type):
    if not signals_list:
        return '<span class="signal-pill none">None</span>'
    html_parts = []
    for sig_name, sig_desc in signals_list:
        title_attr = f' title="{sig_desc}"' if sig_desc else ''
        html_parts.append(f'<span class="signal-pill {signal_type}"{title_attr}>{sig_name}</span>')
    return " ".join(html_parts)

def build_depends_html(slug, name_to_slug=None, anchor_links=False):
    dep_info = WIDGET_DEPENDENCIES.get(slug, {"mandatory": [], "recommended": []})
    mandatory = dep_info.get("mandatory", [])
    recommended = dep_info.get("recommended", [])
    if not mandatory and not recommended:
        return '<span class="signal-pill none">None (Source Widget)</span>'
    parts = []
    for item in mandatory:
        target_slug = name_to_slug.get(item) if name_to_slug else None
        if target_slug:
            href = f"#widget-{target_slug}" if anchor_links else f"{target_slug}.html"
            parts.append(f'<a href="{href}" class="signal-pill depends-mandatory" title="Mandatory upstream dependency">{item}</a>')
        else:
            parts.append(f'<span class="signal-pill depends-mandatory" title="Mandatory upstream dependency">{item}</span>')
    for item in recommended:
        target_slug = name_to_slug.get(item) if name_to_slug else None
        if target_slug:
            href = f"#widget-{target_slug}" if anchor_links else f"{target_slug}.html"
            parts.append(f'<a href="{href}" class="signal-pill depends-recommended" title="Recommended upstream dependency">{item}</a>')
        else:
            parts.append(f'<span class="signal-pill depends-recommended" title="Recommended upstream dependency">{item}</span>')
    return " ".join(parts)


def build_pdf(processed_widgets, name_to_slug):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed; skipping PDF generation.")
        return

    toc_items = []
    widget_sections = []

    for w in processed_widgets:
        slug = w["slug"]
        toc_items.append(
            f'<li class="pdf-toc-item">'
            f'<a href="#widget-{slug}">'
            f'<img src="_static/icons/{w["icon_name"]}" alt="">'
            f'<span>{w["name"]}</span>'
            f'</a>'
            f'</li>'
        )
        inputs_html = build_signals_html(w["inputs"], "input")
        outputs_html = build_signals_html(w["outputs"], "output")
        depends_html = build_depends_html(slug, name_to_slug, anchor_links=True)
        body_html = w["body_html"].replace("../_static/", "_static/")

        widget_sections.append(
            f'<section id="widget-{slug}" class="pdf-widget-section">'
            f'<div class="hero-card">'
            f'<div class="hero-icon"><img src="_static/icons/{w["icon_name"]}" alt="{w["name"]} Icon"></div>'
            f'<div class="hero-body">'
            f'<div class="hero-header-row"><h1 class="hero-title">{w["name"]}</h1></div>'
            f'<p class="hero-description">{w["description"]}</p>'
            f'</div>'
            f'</div>'
            f'<div class="signals-container">'
            f'<div class="signal-group"><span class="signal-label">Inputs:</span> {inputs_html}</div>'
            f'<div class="signal-group"><span class="signal-label">Outputs:</span> {outputs_html}</div>'
            f'</div>'
            f'<div class="depends-container">'
            f'<div class="depends-group"><span class="depends-label">Depends On:</span> {depends_html}</div>'
            f'</div>'
            f'<article class="article-content">{body_html}</article>'
            f'</section>'
        )

    pdf_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Czech Journals - Documentation</title>
    <link rel="stylesheet" href="_static/help_style.css">
    <style>
        * {{
            -webkit-print-color-adjust: exact !important;
            print-color-adjust: exact !important;
        }}
        html, body {{
            display: block !important;
            height: auto !important;
            overflow: visible !important;
            background-color: #ffffff !important;
            margin: 0;
            padding: 0;
        }}
        .pdf-container {{
            max-width: 100%;
            margin: 0 auto;
        }}
        .pdf-toc {{
            background-color: var(--bg-page);
            border: 1px solid var(--border-color);
            border-radius: var(--radius-lg);
            padding: 20px 24px;
            margin-top: 20px;
        }}
        .pdf-toc h2 {{
            font-size: 1.2rem;
            color: var(--text-primary);
            margin-bottom: 14px;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 6px;
        }}
        .pdf-toc-grid {{
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 6px 18px;
            list-style: none;
        }}
        .pdf-toc-item a {{
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 5px 8px;
            border-radius: 6px;
            text-decoration: none;
            color: var(--text-primary);
            font-size: 0.9rem;
            font-weight: 500;
            border-bottom: 1px solid #f1f5f9;
        }}
        .pdf-toc-item img {{
            width: 18px;
            height: 18px;
            flex-shrink: 0;
        }}
        .pdf-widget-section {{
            page-break-before: always;
            break-before: page;
        }}
        .hero-card, .signals-container, .depends-container, .doc-figure {{
            break-inside: avoid;
            page-break-inside: avoid;
        }}
        .article-content {{
            box-shadow: none;
        }}
        .doc-image-wrapper img {{
            max-height: 420px;
            width: auto;
            max-width: 100%;
        }}
    </style>
</head>
<body>
    <div class="pdf-container">
        <section class="hero-card">
            <div class="hero-icon">
                <img src="_static/icons/category.svg" alt="Czech Journals Add-on">
            </div>
            <div class="hero-body">
                <div class="hero-header-row">
                    <h1 class="hero-title">Czech Journals Add-on</h1>
                </div>
                <p class="hero-description">Comprehensive toolset for acquiring, cleaning, lemmatizing, and analyzing Czech media archives in Orange Data Mining ({len(processed_widgets)} widgets).</p>
            </div>
        </section>

        <section class="pdf-toc">
            <h2>Table of Contents</h2>
            <ul class="pdf-toc-grid">
                {"".join(toc_items)}
            </ul>
        </section>

        {"".join(widget_sections)}
    </div>
</body>
</html>"""

    render_html_path = os.path.join(BUILD_DIR, "_pdf_render.html")
    pdf_dest_path = os.path.join(BUILD_DIR, "Czech_Journals_Documentation.pdf")

    with open(render_html_path, "w", encoding="utf-8") as f:
        f.write(pdf_html)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(Path(render_html_path).as_uri(), wait_until="networkidle")
            page.pdf(
                path=pdf_dest_path,
                format="A4",
                print_background=True,
                margin={"top": "14mm", "bottom": "16mm", "left": "14mm", "right": "14mm"},
                display_header_footer=True,
                header_template="<div></div>",
                footer_template=(
                    '<div style="width:100%;font-size:9px;color:#64748b;padding:0 14mm;'
                    'display:flex;justify-content:space-between;font-family:sans-serif;">'
                    '<span>Czech Journals Add-on Documentation</span>'
                    '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span>'
                    '</div>'
                ),
            )
            browser.close()
        print(f"PDF documentation generated: {pdf_dest_path}")
    finally:
        if os.path.exists(render_html_path):
            os.remove(render_html_path)

def build_docs():
    os.makedirs(STATIC_DEST_DIR, exist_ok=True)
    os.makedirs(ICONS_DEST_DIR, exist_ok=True)
    os.makedirs(os.path.join(BUILD_DIR, "widgets"), exist_ok=True)
    os.makedirs(os.path.join(BUILD_DIR, "widgets", "images"), exist_ok=True)
    os.makedirs(os.path.join(BUILD_DIR, "images"), exist_ok=True)

    if os.path.exists(STATIC_SRC_DIR):
        for item in os.listdir(STATIC_SRC_DIR):
            s = os.path.join(STATIC_SRC_DIR, item)
            d = os.path.join(STATIC_DEST_DIR, item)
            if os.path.isfile(s):
                shutil.copy2(s, d)

    if os.path.exists(ICONS_SRC_DIR):
        for item in os.listdir(ICONS_SRC_DIR):
            s = os.path.join(ICONS_SRC_DIR, item)
            d = os.path.join(ICONS_DEST_DIR, item)
            if os.path.isfile(s):
                shutil.copy2(s, d)

    if os.path.exists(IMAGES_SRC_DIR):
        for item in os.listdir(IMAGES_SRC_DIR):
            s = os.path.join(IMAGES_SRC_DIR, item)
            d1 = os.path.join(BUILD_DIR, "widgets", "images", item)
            d2 = os.path.join(BUILD_DIR, "images", item)
            if os.path.isfile(s):
                shutil.copy2(s, d1)
                shutil.copy2(s, d2)
            elif os.path.isdir(s):
                shutil.copytree(s, d1, dirs_exist_ok=True)
                shutil.copytree(s, d2, dirs_exist_ok=True)

    widgets_by_slug = discover_widgets()
    md_files = glob.glob(os.path.join(DOC_DIR, "widgets", "*.md"))

    with open(os.path.join(TEMPLATES_DIR, "widget_page.html"), "r", encoding="utf-8") as f:
        widget_template = f.read()

    with open(os.path.join(TEMPLATES_DIR, "index_page.html"), "r", encoding="utf-8") as f:
        index_template = f.read()

    processed_widgets = []

    for md_file in md_files:
        slug = os.path.splitext(os.path.basename(md_file))[0]
        with open(md_file, "r", encoding="utf-8") as f:
            md_content = f.read()

        first_line = md_content.strip().splitlines()[0].strip()
        widget_title = first_line.lstrip("# ").strip()

        info = widgets_by_slug.get(slug, {
            "name": widget_title,
            "description": "",
            "category": "Czech Journals",
            "icon_name": f"{slug}.svg",
            "slug": slug,
            "priority": 100
        })

        if not info.get("name"):
            info["name"] = widget_title

        inputs, outputs = parse_signals_from_md(md_content)

        one_liner_match = re.search(r'^(?:[^\n]+\n[=]+\n|#[^\n]+\n)\s*\n(.*?)(?=\n\s*(?:Signals\s*\n[-=]+|##|\Z))', md_content, re.DOTALL)
        one_liner = one_liner_match.group(1).strip() if one_liner_match else ""
        if not info.get("description") and one_liner:
            info["description"] = one_liner

        clean_md = re.sub(r'^(?:[^\n]+\n[=]+\n|#[^\n]+\n)\s*\n.*?^Signals\s*\n[-=]+\s*\n.*?(?=\n(?:[A-Z][a-zA-Z0-9\s]+\n[-=]+|##|\Z))', '', md_content, flags=re.DOTALL | re.MULTILINE)
        clean_md = clean_md.strip()

        rendered_html = md_parser.render(clean_md)
        clean_html = enhance_images_in_html(rendered_html)

        processed_widgets.append({
            "slug": slug,
            "name": info["name"],
            "description": info["description"],
            "category": info["category"],
            "icon_name": info["icon_name"],
            "priority": info.get("priority", 100),
            "inputs": inputs,
            "outputs": outputs,
            "body_html": clean_html
        })

    processed_widgets.sort(key=lambda x: x["name"].lower())

    total_count = len(processed_widgets)
    name_to_slug = {w["name"]: w["slug"] for w in processed_widgets}

    for current in processed_widgets:
        sidebar_items = []
        for w in processed_widgets:
            active_cls = " active" if w["slug"] == current["slug"] else ""
            item_html = (
                f'<li class="sidebar-nav-item{active_cls}">'
                f'<a href="{w["slug"]}.html">'
                f'<img src="../_static/icons/{w["icon_name"]}" alt="">'
                f'<span>{w["name"]}</span>'
                f'</a>'
                f'</li>'
            )
            sidebar_items.append(item_html)

        inputs_html = build_signals_html(current["inputs"], "input")
        outputs_html = build_signals_html(current["outputs"], "output")
        depends_html = build_depends_html(current["slug"], name_to_slug)

        page_html = widget_template
        page_html = page_html.replace("{{ WIDGET_NAME }}", current["name"])
        page_html = page_html.replace("{{ WIDGET_CATEGORY }}", current["category"])
        page_html = page_html.replace("{{ WIDGET_DESCRIPTION }}", current["description"])
        page_html = page_html.replace("{{ WIDGET_ICON }}", f"../_static/icons/{current['icon_name']}")
        page_html = page_html.replace("{{ RELATIVE_STATIC }}", "../_static")
        page_html = page_html.replace("{{ RELATIVE_INDEX }}", "../index.html")
        page_html = page_html.replace("{{ TOTAL_WIDGETS }}", str(total_count))
        page_html = page_html.replace("{{ SIDEBAR_ITEMS }}", "\n".join(sidebar_items))
        page_html = page_html.replace("{{ INPUTS_HTML }}", inputs_html)
        page_html = page_html.replace("{{ OUTPUTS_HTML }}", outputs_html)
        page_html = page_html.replace("{{ DEPENDS_HTML }}", depends_html)
        page_html = page_html.replace("{{ ARTICLE_HTML }}", current["body_html"])

        dest_file = os.path.join(BUILD_DIR, "widgets", f"{current['slug']}.html")
        with open(dest_file, "w", encoding="utf-8") as f:
            f.write(page_html)

    index_sidebar_items = []
    catalog_cards = []
    orange_index_list = []

    for w in processed_widgets:
        nav_html = (
            f'<li class="sidebar-nav-item">'
            f'<a href="widgets/{w["slug"]}.html">'
            f'<img src="_static/icons/{w["icon_name"]}" alt="">'
            f'<span>{w["name"]}</span>'
            f'</a>'
            f'</li>'
        )
        index_sidebar_items.append(nav_html)

        card_desc = w["description"] if w["description"] else "Widget description and usage guide."
        card_html = (
            f'<a class="catalog-card" href="widgets/{w["slug"]}.html">'
            f'<div class="catalog-card-header">'
            f'<div class="catalog-card-icon">'
            f'<img src="_static/icons/{w["icon_name"]}" alt="">'
            f'</div>'
            f'<div class="catalog-card-title">{w["name"]}</div>'
            f'</div>'
            f'<div class="catalog-card-desc">{card_desc}</div>'
            f'</a>'
        )
        catalog_cards.append(card_html)

        orange_index_list.append(f'<li><a href="widgets/{w["slug"]}.html">{w["name"]}</a></li>')

    idx_html = index_template
    idx_html = idx_html.replace("{{ TOTAL_WIDGETS }}", str(total_count))
    idx_html = idx_html.replace("{{ SIDEBAR_ITEMS }}", "\n".join(index_sidebar_items))
    idx_html = idx_html.replace("{{ CATALOG_CARDS }}", "\n".join(catalog_cards))
    idx_html = idx_html.replace("{{ ORANGE_INDEX_LIST }}", "\n".join(orange_index_list))

    with open(os.path.join(BUILD_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(idx_html)

    build_pdf(processed_widgets, name_to_slug)

    pkg_help_dir = os.path.join(BASE_DIR, "Addons", "Czech_journals", "doc", "html")
    shutil.copytree(BUILD_DIR, pkg_help_dir, dirs_exist_ok=True)

    print(f"Documentation generated successfully for {total_count} widgets.")

if __name__ == "__main__":
    build_docs()

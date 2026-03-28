import time
import threading
from datetime import datetime, timezone
from collections import defaultdict
import requests
from bs4 import BeautifulSoup, NavigableString
from urllib.parse import quote_plus, unquote_plus

import feedparser
from flask import Flask, render_template_string, request

app = Flask(__name__)

# RSS sources (can be edited freely)
SOURCES = {
    "BBC World": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "BBC Tech": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "Reuters World": "https://feeds.reuters.com/reuters/worldNews",
    "Reuters Tech": "https://feeds.reuters.com/reuters/technologyNews",
    "SCMP China": "https://www.scmp.com/rss/2/feed",
    "China Daily World": "http://www.chinadaily.com.cn/rss/world_rss.xml",
    "China Daily China": "http://www.chinadaily.com.cn/rss/china_rss.xml",
}

APAC_KEYWORDS = [
    "asia", "asia-pacific", "pacific", "apac",
    "china", "beijing", "shanghai", "hong kong", "taiwan",
    "japan", "tokyo", "korea", "seoul",
    "india", "delhi", "pakistan", "bangladesh", "sri lanka",
    "singapore", "malaysia", "thailand", "vietnam", "philippines", "indonesia", "myanmar", "cambodia", "laos",
    "australia", "sydney", "melbourne", "new zealand", "wellington",
]

APAC_SOURCES = {
    "SCMP China",
    "China Daily World",
    "China Daily China",
}

# Keyword-based categories (extend as needed)
CATEGORIES = {
    "科技": ["ai", "人工智能", "芯片", "科技", "技术", "robot", "robotics", "量子", "半导体"],
    "军事": ["军事", "军", "导弹", "战机", "航母", "武器", "defense", "missile"],
    "政治": ["政治", "总统", "首相", "议会", "选举", "government", "election", "policy"],
    "文化": ["文化", "艺术", "电影", "音乐", "展览", "museum", "film", "music"],
    "经济": ["经济", "市场", "股", "通胀", "利率", "finance", "market", "inflation"],
    "社会": ["社会", "民生", "教育", "健康", "疫情", "health", "education"],
    "国际": ["国际", "外交", "联合国", "冲突", "war", "diplomacy", "un"],
}

CACHE = {"items": [], "updated_at": None}
TITLE_ZH_CACHE = {}


def parse_time(entry):
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        if key in entry and entry[key]:
            return datetime.fromtimestamp(time.mktime(entry[key]), tz=timezone.utc)
    return datetime.now(timezone.utc)


def classify(text):
    text_l = text.lower()
    hits = []
    for cat, kws in CATEGORIES.items():
        for kw in kws:
            if kw.lower() in text_l:
                hits.append(cat)
                break
    return hits or ["综合"]


def is_apac(item):
    text = f"{item.get('title','')} {item.get('summary','')} {item.get('source','')}".lower()
    if item.get('source') in APAC_SOURCES:
        return True
    return any(kw in text for kw in APAC_KEYWORDS)


def score_item(ts, cats):
    # recency weight (hours)
    hours = max((datetime.now(timezone.utc) - ts).total_seconds() / 3600, 0.0)
    recency = 1.0 / (1.0 + hours / 6.0)
    cat_bonus = 0.1 * len(cats)
    return recency + cat_bonus


def refresh():
    items = []
    for source, url in SOURCES.items():
        feed = feedparser.parse(url)
        for e in feed.entries[:30]:
            title = e.get("title", "")
            link = e.get("link", "")
            summary = e.get("summary", "")
            ts = parse_time(e)
            cats = classify(f"{title} {summary}")
            image = None
            # try media content or enclosure
            if "media_content" in e and e.media_content:
                image = e.media_content[0].get("url")
            elif "media_thumbnail" in e and e.media_thumbnail:
                image = e.media_thumbnail[0].get("url")
            elif "enclosures" in e and e.enclosures:
                image = e.enclosures[0].get("href")
            items.append({
                "title": title,
                "title_zh": None,
                "link": link,
                "summary": summary,
                "source": source,
                "time": ts,
                "cats": cats,
                "image": image,
                "score": score_item(ts, cats),
            })
    # sort by score desc
    items.sort(key=lambda x: x["score"], reverse=True)
    CACHE["items"] = items
    CACHE["updated_at"] = datetime.now(timezone.utc)


def background_loop():
    while True:
        try:
            refresh()
        except Exception:
            pass
        time.sleep(2 * 60 * 60)  # 2 hours


@app.route("/")
def index():
        items = CACHE["items"][:200]
        updated = CACHE["updated_at"]
        # expose a local viewing URL for each item
        for idx, it in enumerate(items):
                it["local_url"] = "/view?u=" + quote_plus(it["link"])
                if idx < 10:
                        it["title_zh"] = translate_title_cached(it.get("title", ""))
                else:
                        it["title_zh"] = it.get("title", "")
        apac_url = "/apac"

        html = """
        <!doctype html>
        <html lang="zh">
        <head>
                <meta charset="utf-8" />
                <meta name="viewport" content="width=device-width, initial-scale=1" />
                <title>每日要闻</title>
                <style>
button[aria-label="Share"],button[aria-label="Save"],a[aria-label="Share"],a[aria-label="Save"],.ad,.advertisement{display:none!important;}



                        body { font-family: -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial; margin: 0; background:#f5f5f5; color:#111; }
                        .topbar { background:#cc0000; color:#fff; padding:12px 16px; font-weight:700; letter-spacing:0.5px; }
                        .wrap { padding:12px; max-width:900px; margin:0 auto; }
                        .meta { font-size:12px; color:#666; margin:6px 0 12px; }
                        .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap:12px; }
                        .card { background:#fff; border-radius:8px; overflow:hidden; box-shadow:0 1px 3px rgba(0,0,0,.1); display:flex; flex-direction:column; }
                        .thumb { width:100%; height:150px; object-fit:cover; background:#eee; display:block; }
                        .thumb.placeholder { background:linear-gradient(135deg,#eee,#ddd); }
                        .content { padding:10px 12px 12px; flex:1; }
                        .title { font-size:15px; font-weight:700; margin-bottom:6px; line-height:1.35; }
                        .meta2 { font-size:12px; color:#666; margin-bottom:6px; }
                        .tag { display:inline-block; background:#f0f2f5; padding:2px 6px; border-radius:6px; margin-right:4px; font-size:12px; color:#333; }
                        a { text-decoration:none; color:#111; }
                </style>
        </head>
        <body>
                <div class="topbar">每日要闻 <span style="font-weight:400;font-size:12px;">·</span> <a style="color:#fff;text-decoration:underline;" href="/apac" target="_blank">亚太新闻</a></div>
                <div class="wrap">
                        <div class="meta">更新于:{{ updated }}</div>
                        <div class="grid">
                        {% for it in items %}
                                <div class="card">
                                {% if it.image %}
                                        <img class="thumb" src="{{ it.image }}" alt="" />
                                {% else %}
                                        <div class="thumb placeholder"></div>
                                {% endif %}
                                <div class="content">
                                        <div class="title"><a href="{{ it.local_url }}" target="_blank">{{ it.title_zh or it.title }}</a></div>
                                        <div class="meta2">{{ it.source }} · {{ it.time }}</div>
                                        <div>
                                                {% for c in it.cats %}<span class="tag">{{ c }}</span>{% endfor %}
                                        </div>
                                </div>
                                </div>
                        {% endfor %}
                        </div>
                </div>
        </body>
        </html>
        """
        return render_template_string(html, items=items, updated=updated)


@app.route("/apac")
def apac():
        items = [it for it in CACHE["items"] if is_apac(it)][:200]
        updated = CACHE["updated_at"]
        for idx, it in enumerate(items):
                it["local_url"] = "/view?u=" + quote_plus(it["link"])
                if idx < 10:
                        it["title_zh"] = translate_title_cached(it.get("title", ""))
                else:
                        it["title_zh"] = it.get("title", "")

        html = """
        <!doctype html>
        <html lang="zh">
        <head>
                <meta charset="utf-8" />
                <meta name="viewport" content="width=device-width, initial-scale=1" />
                <title>亚太新闻</title>
                <style>


                        body { font-family: -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial; margin: 0; background:#f5f5f5; color:#111; }
                        .topbar { background:#005bbb; color:#fff; padding:12px 16px; font-weight:700; letter-spacing:0.5px; }
                        .wrap { padding:12px; max-width:900px; margin:0 auto; }
                        .meta { font-size:12px; color:#666; margin:6px 0 12px; }
                        .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap:12px; }
                        .card { background:#fff; border-radius:8px; overflow:hidden; box-shadow:0 1px 3px rgba(0,0,0,.1); display:flex; flex-direction:column; }
                        .thumb { width:100%; height:150px; object-fit:cover; background:#eee; display:block; }
                        .thumb.placeholder { background:linear-gradient(135deg,#eee,#ddd); }
                        .content { padding:10px 12px 12px; flex:1; }
                        .title { font-size:15px; font-weight:700; margin-bottom:6px; line-height:1.35; }
                        .meta2 { font-size:12px; color:#666; margin-bottom:6px; }
                        .tag { display:inline-block; background:#f0f2f5; padding:2px 6px; border-radius:6px; margin-right:4px; font-size:12px; color:#333; }
                        a { text-decoration:none; color:#111; }
                </style>
        </head>
        <body>
                <div class="topbar">亚太新闻 <span style="font-weight:400;font-size:12px;">·</span> <a style="color:#fff;text-decoration:underline;" href="/" target="_blank">返回总榜</a></div>
                <div class="wrap">
                        <div class="meta">更新于:{{ updated }}</div>
                        <div class="grid">
                        {% for it in items %}
                                <div class="card">
                                {% if it.image %}
                                        <img class="thumb" src="{{ it.image }}" alt="" />
                                {% else %}
                                        <div class="thumb placeholder"></div>
                                {% endif %}
                                <div class="content">
                                        <div class="title"><a href="{{ it.local_url }}" target="_blank">{{ it.title_zh or it.title }}</a></div>
                                        <div class="meta2">{{ it.source }} · {{ it.time }}</div>
                                        <div>
                                                {% for c in it.cats %}<span class="tag">{{ c }}</span>{% endfor %}
                                        </div>
                                </div>
                                </div>
                        {% endfor %}
                        </div>
                </div>
        </body>
        </html>
        """
        return render_template_string(html, items=items, updated=updated)


def fetch_article_content(url):
    try:
        # skip paywalled domains
        if "nytimes.com" in url:
            return url, ""

        resp = requests.get(url, timeout=10, headers={"User-Agent": "news-agent/1.0"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.content, "lxml")
        # remove scripts/styles
        for s in soup(["script", "style", "noscript", "iframe"]):
            s.extract()
        # remove svg/icons and tiny images
        for s in soup(["svg", "symbol", "use", "icon"]):
            s.extract()
        # remove ad placeholders
        for ad in soup.find_all(text=lambda t: t and any(k in t.lower() for k in ["advertisement", "advertising", "ad"])):
            try:
                ad.extract()
            except Exception:
                pass
        for img in soup.find_all("img"):
            src = (img.get("src") or "").lower()
            w = img.get("width") or ""
            h = img.get("height") or ""
            # drop data/svg, icons, logos, and tiny images
            if "svg" in src or "icon" in src or "logo" in src or "sprite" in src:
                img.extract()
                continue
            try:
                wv = int(str(w)) if str(w).isdigit() else 0
                hv = int(str(h)) if str(h).isdigit() else 0
                if (wv and wv < 100) or (hv and hv < 100):
                    img.extract()
            except Exception:
                pass

        # prefer <article> or <main>
        content = soup.find("article") or soup.find("main")
        if not content:
            # otherwise pick the largest <div> or <section>
            candidates = soup.find_all(["div", "section"], recursive=True)
            best = None
            best_len = 0
            for c in candidates:
                t = c.get_text(strip=True)
                if len(t) > best_len:
                    best_len = len(t)
                    best = c
            content = best or soup.body or soup

        title_tag = soup.find("title")
        title = title_tag.get_text(strip=True) if title_tag else url
        return title, str(content)
    except Exception:
        return url, ""


def translate_html_fragment(html_fragment):
    """Translate visible text nodes in an HTML fragment and return translated HTML."""
    try:
        from deep_translator import GoogleTranslator
        translator_ctor = lambda: GoogleTranslator(source='auto', target='zh-CN')
    except Exception:
        try:
            from googletrans import Translator
            translator_ctor = lambda: Translator()
        except Exception:
            translator_ctor = None

    frag_soup = BeautifulSoup(html_fragment, "lxml")
    if not translator_ctor:
        # translation not available, return original
        return str(frag_soup)

    # collect text nodes to translate
    nodes = []
    texts = []
    for desc in frag_soup.descendants:
        if isinstance(desc, NavigableString):
            parent = desc.parent
            if parent and parent.name and parent.name.lower() in ("script", "style", "noscript", "iframe"):
                continue
            txt = str(desc)
            if txt and txt.strip():
                nodes.append(desc)
                texts.append(txt.strip())

    # translate in chunks to reduce calls
    translated = []
    if translator_ctor is not None:
        tr = translator_ctor()
        # simple chunking
        max_len = 3000
        i = 0
        while i < len(texts):
            chunk = []
            length = 0
            j = i
            while j < len(texts) and length + len(texts[j]) + 1 <= max_len:
                chunk.append(texts[j])
                length += len(texts[j]) + 1
                j += 1
            to_translate = "\n".join(chunk)
            try:
                if hasattr(tr, 'translate') and isinstance(tr, object):
                    # deep_translator's GoogleTranslator.translate accepts string
                    out = tr.translate(to_translate) if tr.__class__.__name__ == 'GoogleTranslator' else tr.translate(to_translate, dest='zh-cn').text
                else:
                    out = to_translate
            except Exception:
                # fallback: translate individually
                out_parts = []
                for s in chunk:
                    try:
                        if tr.__class__.__name__ == 'GoogleTranslator':
                            out_parts.append(tr.translate(s))
                        else:
                            out_parts.append(tr.translate(s, dest='zh-cn').text)
                    except Exception:
                        out_parts.append(s)
                out = "\n".join(out_parts)

            parts = out.split('\n')
            if len(parts) != len(chunk):
                # if split mismatch, translate one-by-one
                for s in chunk:
                    try:
                        if tr.__class__.__name__ == 'GoogleTranslator':
                            translated.append(tr.translate(s))
                        else:
                            translated.append(tr.translate(s, dest='zh-cn').text)
                    except Exception:
                        translated.append(s)
            else:
                translated.extend(parts)
            i = j

    # apply translations back to nodes
    for node, t in zip(nodes, translated):
        try:
            node.replace_with(t)
        except Exception:
            pass

    return str(frag_soup)


def translate_text(text):
    # Try deep_translator (Google) first, fallback to googletrans, otherwise return original with note
    try:
        from deep_translator import GoogleTranslator
        # chunking to avoid service limits
        max_len = 4000
        parts = [text[i:i+max_len] for i in range(0, len(text), max_len)]
        out = []
        for p in parts:
            out.append(GoogleTranslator(source='auto', target='zh-CN').translate(p))
        return "\n\n".join(out)
    except Exception:
        try:
            from googletrans import Translator
            tr = Translator()
            res = tr.translate(text, dest='zh-cn')
            return res.text
        except Exception:
            return "(翻译不可用)\n\n" + text


def translate_title_cached(title):
    if not title:
        return title
    if title in TITLE_ZH_CACHE:
        return TITLE_ZH_CACHE[title]
    try:
        zh = translate_text(title)
        TITLE_ZH_CACHE[title] = zh
        return zh
    except Exception:
        return title


@app.route('/view')
def view_article():
        url = request.args.get('u')
        if not url:
                return "缺少参数 u"
        url = unquote_plus(url)

        title, html_fragment = fetch_article_content(url)
        if not html_fragment:
                return f"无法抓取文章:{url}"

        # translate visible text nodes but keep original HTML structure (images, links)
        translated_html = translate_html_fragment(html_fragment)

        page = f"""
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial;padding:18px;max-width:900px;margin:0 auto;}}
img{{max-width:100%;height:auto;}}
.tts-bar{{display:flex;gap:10px;align-items:center;margin:10px 0 20px;}}
.btn{{background:#111;color:#fff;border:none;border-radius:6px;padding:8px 12px;cursor:pointer;}}
.btn.secondary{{background:#666;}}
.select{{padding:6px;border-radius:6px;}}
button[aria-label="Share"],button[aria-label="Save"],a[aria-label="Share"],a[aria-label="Save"],.ad,.advertisement{{display:none!important;}}
</style>
</head>
<body>
<h1>{title}</h1>
<p><a href="{url}" target="_blank">查看原文</a></p>
<div class="tts-bar">
  <button class="btn" id="tts-play">朗读中文</button>
  <button class="btn secondary" id="tts-toggle">暂停</button>
  <label>语速
    <select class="select" id="tts-rate">
      <option value="1" selected>1x</option>
      <option value="1.2">1.2x</option>
      <option value="1.4">1.4x</option>
      <option value="1.6">1.6x</option>
      <option value="1.8">1.8x</option>
      <option value="2.0">2x</option>
    </select>
  </label>
</div>
<hr />
<h2>中文译文</h2>
<div id="zh-content">{translated_html}</div>
<hr />
<h2>原文（保留结构）</h2>
<div>{html_fragment}</div>
<script>
(function(){{
  const playBtn=document.getElementById('tts-play');
  const toggleBtn=document.getElementById('tts-toggle');
  const rateSel=document.getElementById('tts-rate');
  const zh=document.getElementById('zh-content');
  function speak(){{
    if(!('speechSynthesis' in window)) {{alert('浏览器不支持朗读');return;}}
    const s=window.speechSynthesis;
    s.cancel();
    const rawTitle=document.querySelector('h1')?.innerText?.trim()||'';
    const title=/[A-Za-z]/.test(rawTitle)?'':rawTitle;
    const body=zh.innerText.trim();
    const cleaned=body.split('
').map(s=>s.trim()).filter(Boolean).filter(l=>!/(分钟|小时|天)前/.test(l) && !/(分享|保存|广告)/.test(l)).join('。 ');
    const safeBody=cleaned && cleaned.length>0 ? cleaned : body;
    const combined=(title?('标题：'+title+'。 '):'')+safeBody;
    if(!combined){{alert('没有可朗读内容');return;}}
    const rate=parseFloat(rateSel.value||'1.0');
    const voices=s.getVoices();
    const zhVoice=voices.find(v=>v.lang && v.lang.toLowerCase().startsWith('zh'));
    const u=new SpeechSynthesisUtterance(combined);
    u.lang='zh-CN';
    u.rate=rate;
    u.pitch=1.0;
    if(zhVoice) u.voice=zhVoice;
    s.speak(u);
  }}
  playBtn.addEventListener('click', speak);
  toggleBtn.addEventListener('click', ()=>{{
    const s=window.speechSynthesis;
    if(s.speaking && !s.paused){{s.pause(); toggleBtn.innerText='继续';}}
    else if(s.paused){{s.resume(); toggleBtn.innerText='暂停';}}
  }});
}})();
</script>
</body>
</html>
"""

        return page


if __name__ == "__main__":
    refresh()
    t = threading.Thread(target=background_loop, daemon=True)
    t.start()
    app.run(host="0.0.0.0", port=8505)
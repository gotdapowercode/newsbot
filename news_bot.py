import requests
import base64
import re
import time
import random
import html  # <--- NEW TOOL: Decodes WordPress symbols
from newspaper import Article, Config

# --- YOUR CONFIGURATION ---
NEWS_API_KEY = "1084a3be032042cb82cf247f3dc6af23"
WP_USER = "xiaoyu"
WP_APP_PASS = "IEB3 TGND nmZb Lm4o aLiX LOqb"
WP_BASE_URL = "https://rhinoeasy.com/index.php?rest_route="

SAFE_SOURCES = {
    "finance": "cnbc.com,businessinsider.com,fortune.com,finance.yahoo.com",
    "tech": "techcrunch.com,theverge.com,engadget.com,venturebeat.com,wired.com",
    "sport": "bleacherreport.com,cbssports.com,sbnation.com",
    "entertainment": "people.com,variety.com,deadline.com,tmz.com",
    "international": "aljazeera.com,npr.org,bbc.com,cbc.ca,dw.com"
}

CATEGORY_IDS = {
    "recommended": 3, "international": 4, "finance": 9,
    "sport": 5, "tech": 6, "entertainment": 8
}

session = requests.Session()


def clean_string(text):
    """
    Decodes HTML entities (like &#8217;) AND removes punctuation
    so 'Apple's' matches 'Apples'.
    """
    if not text: return ""
    # 1. Turn special codes back into real text
    decoded = html.unescape(text)
    # 2. Strip everything that isn't a letter or number
    return re.sub(r'[\W_]+', '', decoded).lower()


def get_all_existing_titles():
    """DEEP MEMORY: Fetches EVERY post title from your site."""
    print("Loading RhinoEasy database memory...")
    all_titles = set()
    page = 1

    while True:
        try:
            url = f"{WP_BASE_URL}/wp/v2/posts&per_page=100&page={page}"
            response = session.get(url, timeout=15)

            if response.status_code != 200:
                if page == 1:
                    print(f"Connection Check: Status {response.status_code} (This is normal if site is empty)")
                break

            posts = response.json()
            if not posts: break

            for post in posts:
                # Now uses the UPDATED clean_string to read hidden codes
                all_titles.add(clean_string(post['title']['rendered']))

            print(f" - Indexed Page {page} ({len(posts)} posts found)")
            page += 1

        except Exception as e:
            print(f"Memory Error on page {page}: {e}")
            break

    print(f"Memory Loaded: {len(all_titles)} existing articles known.\n")
    return list(all_titles)


def get_full_article_content(url):
    time.sleep(random.uniform(3, 6))

    user_agents = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    ]

    config = Config()
    config.browser_user_agent = random.choice(user_agents)
    config.request_timeout = 20

    custom_headers = {
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': 'https://www.google.com/',
        'Connection': 'keep-alive'
    }

    try:
        resp = session.get(url, headers=custom_headers, timeout=20)
        if resp.status_code == 200:
            article = Article(url, config=config)
            article.download(input_html=resp.text)
            article.parse()
            if article.text and len(article.text) > 400:
                return article.text.replace('\n', '<br><br>')
    except:
        pass
    return None


def upload_image_to_wp(image_url):
    if not image_url: return None
    try:
        img_data = session.get(image_url, timeout=15).content
        headers = {
            'Content-Type': 'image/jpeg',
            'Content-Disposition': 'attachment; filename=news_image.jpg',
            'Authorization': 'Basic ' + base64.b64encode(f"{WP_USER}:{WP_APP_PASS}".encode()).decode()
        }
        res = requests.post(f"{WP_BASE_URL}/wp/v2/media", data=img_data, headers=headers)
        return res.json()['id'] if res.status_code == 201 else None
    except:
        return None


def post_to_wordpress(title, source_url, main_cat_id, image_url, is_popular=False):
    full_body = get_full_article_content(source_url)
    if not full_body: return "Skipped (Content too short or blocked)"

    credentials = f"{WP_USER}:{WP_APP_PASS}"
    token = base64.b64encode(credentials.encode()).decode()
    headers = {'Authorization': f'Basic {token}'}

    media_id = upload_image_to_wp(image_url)
    category_list = [main_cat_id]
    if is_popular: category_list.append(CATEGORY_IDS["recommended"])

    payload = {
        "title": title,
        "content": f"<p>{full_body}</p><br><br><strong>Source: RhinoEasy News</strong>",
        "categories": category_list,
        "status": "publish",
        "featured_media": media_id
    }

    res = requests.post(f"{WP_BASE_URL}/wp/v2/posts", json=payload, headers=headers)
    return res.status_code


def fetch_and_upload():
    existing_titles = get_all_existing_titles()

    if len(existing_titles) == 0:
        print("Memory is 0. If you have no posts, this is normal. Proceeding...")

    tasks = [
        ("finance", CATEGORY_IDS["finance"], "Finance"),
        ("tech", CATEGORY_IDS["tech"], "Tech"),
        ("sport", CATEGORY_IDS["sport"], "Sport"),
        ("entertainment", CATEGORY_IDS["entertainment"], "Entertainment"),
        ("international", CATEGORY_IDS["international"], "International")
    ]

    for query_key, wp_id, label in tasks:
        print(f"\n--- Processing {label} ---")
        safe_domains = SAFE_SOURCES.get(query_key, "")

        pop_url = f"https://newsapi.org/v2/everything?domains={safe_domains}&sortBy=popularity&pageSize=5&language=en&apiKey={NEWS_API_KEY}"
        norm_url = f"https://newsapi.org/v2/everything?domains={safe_domains}&sortBy=publishedAt&pageSize=15&language=en&apiKey={NEWS_API_KEY}"

        for url, is_pop in [(pop_url, True), (norm_url, False)]:
            try:
                r = session.get(url).json()
                articles = r.get('articles', [])
                target_count = 2 if is_pop else 8
                success_count = 0

                for art in articles:
                    if success_count >= target_count: break
                    if art['title']:
                        # The NEW clean_string ensures a perfect match now
                        clean_t = clean_string(art['title'])

                        if clean_t in existing_titles:
                            print(f"  [Duplicate] Skipped: {art['title'][:30]}...")
                            continue

                        status = post_to_wordpress(art['title'], art['url'], wp_id, art['urlToImage'], is_pop)

                        if status == 201:
                            print(f"  [SUCCESS] New Post: {art['title'][:40]}...")
                            existing_titles.append(clean_t)
                            success_count += 1
                        else:
                            print(f"  [Info] {status}")
            except Exception as e:
                print(f"  Error in {label}: {e}")


if __name__ == "__main__":
    fetch_and_upload()
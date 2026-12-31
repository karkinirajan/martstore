import json
import re

import pytest
from django.urls import reverse

from products.models import Product
from stores import seo

from .helpers import other_store, stock, visitor


def scripts(page):
    found = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    return {data["@type"]: data for data in map(json.loads, found)}


def test_product_page_metadata(client, make_product):
    rice = make_product(name="Jira </script> Rice")
    page = client.get(rice.get_absolute_url()).content.decode()
    data = scripts(page)
    assert data["Product"]["name"] == "Jira </script> Rice, 5 kg"
    assert data["Product"]["offers"]["price"] == "600.00"
    assert data["Product"]["offers"]["priceCurrency"] == "NPR"
    assert "aggregateRating" not in data["Product"]
    assert [i["name"] for i in data["BreadcrumbList"]["itemListElement"]][:2] == [
        "Departments",
        "Rice & Dal",
    ]
    address = f"http://testmart.martsummit.test{rice.get_absolute_url()}"
    assert f'<link rel="canonical" href="{address}">' in page
    assert '<meta property="og:image" content="http://testmart.martsummit.test/static/' in page
    assert "| Test Mart</title>" in page and "noindex" not in page


def test_prices_use_the_stores_currency():
    shop = other_store(currency="USD")
    goods = stock(shop, price="4.5", mrp="4.5")
    page = visitor(shop).get(goods.get_absolute_url()).content.decode()
    assert "$4.50" in page and "Rs." not in page
    assert scripts(page)["Product"]["offers"]["priceCurrency"] == "USD"


@pytest.mark.parametrize("name", ["index", "departments", "offers", "search", "stores", "about"])
def test_public_pages_have_one_title_description_and_h1(client, rice, name):
    page = client.get(reverse(name)).content.decode()
    assert len(re.findall("<title>", page)) == len(re.findall("<h1", page)) == 1
    assert len(re.findall('<meta name="description" content="[^"]{20,}', page)) == 1


def test_private_and_filtered_pages_are_not_listed(client, rice):
    for url in (reverse("cart"), reverse("login"), reverse("track"), "/shop/?q=rice"):
        page = client.get(url).content.decode()
        assert '<meta name="robots" content="noindex">' in page, url
        assert "canonical" not in page, url


def test_later_pages_keep_their_own_canonical(client, make_product):
    for n in range(60):
        make_product(name=f"Rice {n}")
    page = client.get("/shop/?page=2").content.decode()
    assert '<link rel="canonical" href="http://testmart.martsummit.test/shop/?page=2">' in page
    assert ", page 2 | Test Mart</title>" in page


def test_an_empty_shelf_is_not_listed(client, shelf):
    assert "noindex" in client.get(shelf.get_absolute_url()).content.decode()


def test_robots_and_sitemaps(client, rice, make_product):
    assert "/offers/" not in client.get("/sitemap-pages.xml").content.decode()
    make_product(name="Cheap Rice", mrp=900)
    make_product(name="Hidden Rice", is_active=False)
    robots = client.get("/robots.txt").content.decode()
    assert "Sitemap: http://testmart.martsummit.test/sitemap.xml" in robots
    assert "Disallow: /staff/" in robots
    index = client.get("/sitemap.xml").content.decode()
    sections = re.findall(r"<loc>http://testmart.martsummit.test(/sitemap-\w+\.xml)</loc>", index)
    assert len(sections) == 4
    listed = "".join(client.get(section).content.decode() for section in sections)
    locations = re.findall(r"<loc>http://testmart.martsummit.test(.*?)</loc>", listed)
    assert rice.get_absolute_url() in locations and rice.category.get_absolute_url() in locations
    assert "hidden" not in listed.lower()
    for path in locations:
        page = client.get(path)
        assert page.status_code == 200 and "noindex" not in page.content.decode(), path


def test_the_platforms_sitemap(platform):
    pages = platform.get("/sitemap-pages.xml").content.decode()
    locations = re.findall(r"<loc>http://martsummit\.test(.*?)</loc>", pages)
    assert len(locations) == 8
    for path in locations:
        page = platform.get(path)
        text = page.content.decode()
        assert page.status_code == 200 and "noindex" not in text, path
        assert len(re.findall("<h1", text)) == 1, path
        assert f'<link rel="canonical" href="http://martsummit.test{path}">' in text, path


def test_manifest_carries_the_stores_name_and_colour(client, store, platform):
    store.brand_colour = "#1a7341"
    store.save()
    data = client.get("/site.webmanifest").json()
    assert (data["name"], data["theme_color"]) == ("Test Mart", "#1a7341")
    assert platform.get("/site.webmanifest").json()["name"] == "MartSummit"
    assert "--gurans: #1a7341" in client.get("/").content.decode()


def test_missing_pages_are_404_on_both_sites(client, platform):
    for site in (client, platform):
        page = site.get("/nothing-here/")
        assert page.status_code == 404 and "This page is not here" in page.content.decode()


def test_clip_cuts_at_a_word():
    assert seo.clip("a  b\nc") == "a b c"
    assert seo.clip("word " * 60, 20) == "word word word…"


def test_store_data_leaves_out_what_is_empty(store):
    data = seo.store_data(store, [])
    assert "telephone" not in data and "logo" not in data
    assert data["address"]["addressCountry"] == "NP"


def test_no_product_is_needed(client):
    assert not Product.objects.exists()
    assert client.get("/").status_code == 200

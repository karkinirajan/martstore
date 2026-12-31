import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from products import importing
from products.models import Brand, Product
from stores.models import Plan

HEAD = "sku,name,category,brand,size,price,mrp,stock,description\n"


def load(store, text):
    return importing.import_products(store, text.encode("utf-8-sig"))


def test_import_adds_and_updates(store, rice):
    text = HEAD + (
        f'{rice.p_sku},Jira Rice,rice,,5 kg,"1,250",1300,7,\n'
        "N1,बासमती Rice,Rice,Asha,1 kg,150,,3,Long grain\n"
        "N2,Brown Rice,Rice,asha,1 kg,170,,0,\n"
    )
    assert load(store, text) == (2, 1)
    rice.refresh_from_db()
    assert (rice.price, rice.mrp, rice.quantity, rice.location) == (1250, 1300, 7, "Aisle 2")
    new = Product.objects.get(p_sku="N1")
    assert (new.mrp, new.brand.name, new.category) == (150, "Asha", rice.category)
    assert Brand.objects.count() == 1


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ("A,Rice,Nowhere,,,10,,1,", "no category called"),
        ("A,Rice,Rice,,,ten,,1,", "not a number"),
        ("A,Rice,Rice,,,NaN,,1,", "between 0"),
        ("A,Rice,Rice,,,0,,1,", "above 0"),
        ("A,Rice,Rice,,,10,5,1,", "lower than price"),
        ("A,Rice,Rice,,,10,,-1,", "whole number"),
        (",Rice,Rice,,,10,,1,", "both needed"),
        ("A,Rice,Rice,,,10,,1,\nA,Rice,Rice,,,10,,1,", "twice"),
    ],
)
def test_one_bad_row_stops_the_whole_file(store, shelf, row, problem):
    with pytest.raises(importing.ImportProblems) as error:
        load(store, f"{HEAD}GOOD,Good Rice,Rice,,,10,,1,\n{row}\n")
    assert problem in " ".join(error.value.args[0])
    assert not Product.objects.exists()


def test_files_that_are_not_a_product_list(store):
    for data in (b"", b"a,b\n1,2\n", HEAD.encode(), b"\xff\xfe\x00", b"x" * 2_100_000):
        with pytest.raises(importing.ImportProblems):
            importing.import_products(store, data)


def test_the_plan_limit_covers_imports(store, shelf):
    store.is_complimentary = False
    store.plan = Plan.objects.create(
        name="S", slug="s", monthly_price=100, yearly_price=100, max_products=1
    )
    row = "{0},Rice {0},Rice,,,10,,1,\n"
    with pytest.raises(importing.ImportProblems, match="room for 1"):
        load(store, HEAD + row.format("A") + row.format("B"))
    assert load(store, HEAD + row.format("A")) == (1, 0)


def test_an_export_can_be_uploaded_again(client, manager, rice):
    client.force_login(manager)
    data = client.get(reverse("export_products")).content
    file = SimpleUploadedFile("p.csv", data, "text/csv")
    reply = client.post(reverse("import_products"), {"file": file}, follow=True)
    assert "0 products added and 1 updated" in reply.content.decode()


def test_a_name_that_looks_like_a_formula_is_exported_as_text(store, make_product):
    sneaky = make_product(name="=HYPERLINK(1)", p_sku="-1")
    data = importing.export_products()
    assert "'=HYPERLINK(1)" in data and "\n'-1," in data
    assert importing.import_products(store, data.encode()) == (0, 1)
    sneaky.refresh_from_db()
    assert (sneaky.name, sneaky.p_sku) == ("=HYPERLINK(1)", "-1")

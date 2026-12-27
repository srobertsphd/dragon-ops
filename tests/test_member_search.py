from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from members.models import Member, MemberType

pytestmark = pytest.mark.django_db


@pytest.fixture
def search_client(client, django_user_model):
    client.force_login(django_user_model.objects.create_user(username="desk"))
    return client


@pytest.fixture
def member():
    return Member.objects.create(
        member_type=MemberType.objects.create(
            member_type="Regular", member_dues=30, num_months=1
        ),
        first_name="Alex",
        last_name="Smith",
        member_id=124,
        email="alex@example.com",
        expiration_date=timezone.now().date() - timedelta(days=1),
        date_joined=date.today() - timedelta(days=10),
    )


def test_search_requires_login(client):
    response = client.get("/search/", {"q": "Smith"})
    assert response.status_code == 302
    assert "next=" in response.url


def test_idle_search(search_client, member):
    response = search_client.get("/search/", {"q": "  "})
    html = response.content.decode().split('<section class="card"')[1]
    assert not response.context["has_lookup"]
    assert response.context["active_members_count"] == 1
    assert response.context["total_payments_count"] == 0
    assert response.context["available_ids_count"] == 999
    assert html.index("Active Members") < html.index('name="q"') < html.index("<details>")
    assert "No members found" not in html
    assert "Add Member" not in html


@pytest.mark.parametrize(
    "params",
    [{"q": "lex"}, {"q": "SMI"}, {"q": "124"}, {"recent": "30"}, {"browse": "S-U"}],
)
def test_lookup_results(search_client, member, params):
    response = search_client.get("/search/", params)
    html = response.content.decode()
    link = reverse("members:member_detail", args=[member.member_uuid])
    assert html.index('name="q"') < html.index("1 match<") < html.index(link)
    assert "<details>" in html
    assert "Alex Smith" in html and "#124" in html
    assert "Regular" in html and "alex@example.com" in html
    assert "Expired" in html and "search-status active" in html
    assert "active_members_count" not in response.context
    assert "Total Payments" not in html
    assert 'href="/search/">Clear</a>' in html


def test_status_filter_and_no_matches(search_client, member):
    response = search_client.get("/search/", {"q": "Smith", "status": "inactive"})
    html = response.content.decode()
    assert "0 matches" in html and "No members found" in html
    assert "Inactive only" in html and 'value="Smith"' in html
    assert "Available IDs" not in html and "Alex Smith" not in html
    assert "total_payments_count" not in response.context
    assert "Add Member" not in html.split('<section class="card"')[1]


def test_name_order_prefers_exact_then_prefix_and_active_within_rank(search_client, member):
    for first_name, last_name, status in [
        ("Bobby", "Adams", "inactive"),
        ("Bob", "Baker", "inactive"),
        ("Bob", "Young", "active"),
        ("Jo", "McBob", "active"),
        ("Sue", "Bobson", "active"),
    ]:
        Member.objects.create(
            first_name=first_name,
            last_name=last_name,
            status=status,
            member_type=member.member_type,
            expiration_date=member.expiration_date,
            date_joined=member.date_joined,
        )

    response = search_client.get("/search/", {"q": "bOB"})
    assert [item.full_name for item in response.context["members"]] == [
        "Bob Young",
        "Bob Baker",
        "Sue Bobson",
        "Bobby Adams",
        "Jo McBob",
    ]


@pytest.mark.parametrize(
    "status,days,style",
    [
        ("active", -1, "expired"),
        ("active", 0, "soon"),
        ("active", 30, "soon"),
        ("active", 31, "text-body-secondary"),
        ("inactive", -1, "text-body-secondary"),
        ("inactive", 1, "text-body-secondary"),
    ],
)
def test_expiration_warnings(search_client, member, status, days, style):
    member.status = status
    member.expiration_date = timezone.now().date() + timedelta(days=days)
    member.save()
    html = search_client.get("/search/", {"q": "Smith"}).content.decode()
    assert f'class="search-status {status}"' in html
    assert f'class="search-expiration {style}"' in html
    assert ("Expiring soon" in html) == (style == "soon")


@pytest.mark.parametrize(
    "query,normalized",
    [
        ("  aLeX   sMiTh  ", "aLeX sMiTh"),
        ("Alex\tSm", "Alex Sm"),
        ("lex sm", "lex sm"),
    ],
)
def test_full_name_search(search_client, member, query, normalized):
    response = search_client.get("/search/", {"q": query})
    assert response.context["query"] == normalized
    assert list(response.context["members"]) == [member]


def test_full_name_ranking_and_duplicate_names(search_client, member):
    def create_member(first, last, status):
        return Member.objects.create(
            first_name=first,
            last_name=last,
            status=status,
            member_type=member.member_type,
            date_joined=member.date_joined,
            expiration_date=member.expiration_date,
        )

    duplicate = create_member("Alex", "Smith", "active")
    inactive = create_member("Alex", "Smith", "inactive")
    prefix = create_member("Alex", "Smithson", "active")
    partial = create_member("Jo Alex", "Smith", "active")
    create_member("Alex", "Jones", "active")

    response = search_client.get("/search/", {"q": "alex smith"})
    matches = list(response.context["members"])
    assert matches[:2] == sorted([member, duplicate], key=lambda m: m.member_uuid)
    assert matches[2:] == [inactive, prefix, partial]
    assert response.content.count(b'class="search-result"') == 5


@pytest.mark.parametrize("query", ["124", "#124", " #00124 ", "# 124"])
def test_number_lookup_only_matches_current_holder(search_client, member, query):
    previous = Member.objects.create(
        first_name="Previous",
        last_name="Holder",
        status="inactive",
        preferred_member_id=member.member_id,
        member_type=member.member_type,
        date_joined=member.date_joined,
        expiration_date=member.expiration_date,
    )
    response = search_client.get("/search/", {"q": query})
    assert list(response.context["members"]) == [member]
    assert not search_client.get(
        "/search/", {"q": query, "status": "inactive"}
    ).context["members"]
    by_name = search_client.get("/search/", {"q": "Previous Holder"})
    assert list(by_name.context["members"]) == [previous]
    assert "#124" not in by_name.content.decode()


def test_hash_is_encoded_in_status_links(search_client, member):
    response = search_client.get("/search/?q=%23124")
    assert 'href="?status=active&amp;q=%23124"' in response.content.decode()


@pytest.mark.parametrize("query", ["#0", "1001", "9" * 40, "#" + "9" * 40])
def test_out_of_range_id_returns_empty_results(search_client, member, query):
    response = search_client.get("/search/", {"q": query})
    assert response.status_code == 200
    assert "No members found" in response.content.decode()


@pytest.mark.parametrize("query", ["Alex Smith", "#124"])
def test_query_overrides_old_lists_but_keeps_status(search_client, member, query):
    params = {"q": query, "recent": "30", "browse": "A-C", "status": "active"}
    response = search_client.get("/search/", params)
    assert list(response.context["members"]) == [member]
    assert response.context["recent_filter"] == response.context["browse_range"] == ""
    assert response.context["status_filter"] == "active"
    params["status"] = "inactive"
    assert not search_client.get("/search/", params).context["members"]

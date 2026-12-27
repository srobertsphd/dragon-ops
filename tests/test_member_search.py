from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs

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
    assert "Alex Smith" in html and "Member number </span>124</span>" in html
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
    row = html.split('class="search-result"')[1]
    assert ("Expiring soon" in row) == (style == "soon")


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
    assert "search-number" not in by_name.content.decode()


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


@pytest.fixture
def expiry_members(monkeypatch, member):
    now = datetime(2026, 12, 26, 23, 30, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: now)
    member.expiration_date = now.date() - timedelta(days=1)
    member.save()
    for days, status in [
        (-12, "active"),
        (-1, "inactive"),
        (0, "active"),
        (0, "deceased"),
        (30, "active"),
        (30, "inactive"),
        (31, "active"),
    ]:
        Member.objects.create(
            first_name="Taylor",
            last_name="Smith",
            status=status,
            member_type=member.member_type,
            date_joined=now.date() - timedelta(days=100),
            expiration_date=now.date() + timedelta(days=days),
        )
    return now.date()


@pytest.mark.parametrize("expiry,offsets", [("expired", [-1, -12]), ("soon", [0, 30])])
def test_expiry_lookup_boundaries_and_order(search_client, expiry_members, expiry, offsets):
    idle = search_client.get("/search/").content.decode()
    assert f'href="?expiry={expiry}"' in idle
    result = search_client.get("/search/", {"expiry": expiry})
    assert result.context["status_filter"] == "active"
    assert [m.expiration_date for m in result.context["members"]] == [
        expiry_members + timedelta(days=offset) for offset in offsets
    ]
    html = result.content.decode()
    assert 'class="search-shortcuts' not in html
    assert 'name="status" value="active"' in html
    assert f'name="expiry" value="{expiry}"' in html
    assert "Active · " in html and "Active Members" not in html


@pytest.mark.parametrize("query", ["Alex Sm", "#124"])
def test_expiry_search_and_removal(search_client, expiry_members, member, query):
    response = search_client.get("/search/", {"q": query, "expiry": "expired"})
    assert list(response.context["members"]) == [member]
    empty = search_client.get("/search/", {"q": query, "expiry": "soon"})
    assert not empty.context["members"]
    html = empty.content.decode()
    assert "No members found" in html
    assert 'class="applied-filter" href="/search/?q=' in html
    assert "Remove filters" in html


def test_status_only_lookup_and_invalid_expiry(search_client, expiry_members):
    result = search_client.get("/search/", {"status": "inactive", "expiry": "bad"})
    assert [m.status for m in result.context["members"]] == ["inactive", "inactive"]
    assert result.context["expiry"] == ""
    assert not search_client.get("/search/", {"expiry": "bad"}).context["has_lookup"]


@pytest.mark.parametrize(
    "params",
    [
        {"q": "Smith", "status": "active", "expiry": "expired"},
        {"recent": "30", "status": "active"},
        {"browse": "S-U"},
        {"status": "active"},
    ],
)
def test_stable_pagination_and_filter_links(search_client, member, params):
    Member.objects.bulk_create(
        [
            Member(
                first_name="Alex",
                last_name="Smith",
                member_type=member.member_type,
                date_joined=member.date_joined,
                expiration_date=member.expiration_date,
            )
            for _ in range(25)
        ]
    )
    first = search_client.get("/search/", params)
    second = search_client.get("/search/", {**params, "page": 2})
    assert first.context["page"].number == 1
    assert second.context["page"].number == 2
    assert len(first.context["members"]) == 25
    assert len(second.context["members"]) == 1
    assert "26 matches" in second.content.decode()
    assert 'rel="next"' in first.content.decode()
    assert 'rel="prev"' in second.content.decode()
    assert "page=2" not in second.content.decode().split("</form>")[0]
    assert parse_qs(first.context["page_query"]) == {k: [v] for k, v in params.items()}
    combined = [*first.context["members"], *second.context["members"]]
    assert [m.pk for m in combined] == sorted(Member.objects.values_list("pk", flat=True))


def test_switching_expiry_and_status_keeps_query(search_client, expiry_members):
    html = search_client.get("/search/?q=%23124&expiry=expired").content.decode()
    assert 'href="?status=all&amp;q=%23124"' in html
    assert 'href="?status=inactive&amp;q=%23124"' in html
    assert 'href="?status=active&amp;q=%23124">Any' in html
    assert 'href="?expiry=soon&amp;q=%23124"' in html
    assert 'href="/search/?q=%23124"' in html

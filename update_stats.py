import datetime
import json
import os
import re
import urllib.request

USERNAME = os.environ.get("GH_USERNAME", "pajarrrs")
TOKEN = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN") or ""
BIRTHDAY = datetime.date(2005, 2, 23)


def calc_uptime(bday: datetime.date) -> str:
    # Use WIB (UTC+7)
    now_wib = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).date()
    years = now_wib.year - bday.year
    months = now_wib.month - bday.month
    days = now_wib.day - bday.day
    if days < 0:
        months -= 1
        prev_month_last = now_wib.replace(day=1) - datetime.timedelta(days=1)
        days += prev_month_last.day
    if months < 0:
        years -= 1
        months += 12
    y_lbl = "year" if years == 1 else "years"
    m_lbl = "month" if months == 1 else "months"
    d_lbl = "day" if days == 1 else "days"
    bday_icon = " 🎂" if (months == 0 and days == 0) else ""
    return f"{years} {y_lbl}, {months} {m_lbl}, {days} {d_lbl}{bday_icon}"


def fetch_github_stats():
    if not TOKEN:
        return None
    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        ownedRepos: repositories(first: 100, ownerAffiliations: [OWNER]) {
          totalCount
          nodes { stargazers { totalCount } }
        }
        allRepos: repositories(first: 100, ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) {
          totalCount
          nodes {
            nameWithOwner
            isFork
            defaultBranchRef {
              target {
                ... on Commit {
                  history(first: 100) {
                    nodes {
                      author { name email user { login } }
                      additions
                      deletions
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "pajarrrs-profile-updater",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        print("GraphQL errors:", data["errors"])
        return None

    u = data["data"]["user"]
    stars = sum(n["stargazers"]["totalCount"] for n in u["ownedRepos"]["nodes"])
    commits = 0
    loc_add = 0
    loc_del = 0
    for r in u["allRepos"]["nodes"]:
        if r.get("isFork"):
            continue
        ref = r.get("defaultBranchRef")
        if not ref or not ref.get("target"):
            continue
        for c in ref["target"]["history"]["nodes"]:
            au = c.get("author") or {}
            login = (au.get("user") or {}).get("login")
            nm = (au.get("name") or "").lower()
            em = (au.get("email") or "").lower()
            if login == USERNAME or "pajar" in nm or "pajar" in em or r["nameWithOwner"].startswith(f"{USERNAME}/"):
                commits += 1
                loc_add += c["additions"]
                loc_del += c["deletions"]

    return {
        "repos": u["ownedRepos"]["totalCount"],
        "contrib": u["allRepos"]["totalCount"],
        "stars": stars,
        "followers": u["followers"]["totalCount"],
        "commits": commits,
        "loc_add": loc_add,
        "loc_del": loc_del,
        "loc_net": loc_add - loc_del,
    }


LINE_WIDTH = 60
PIPE_COL = 38


def dots_for(total_width: int, used_chars: int) -> str:
    n = max(1, total_width - used_chars - 2)
    return " " + ("." * n) + " "


def replace_by_id(svg: str, elem_id: str, new_val: str) -> str:
    pattern = rf'(<tspan[^>]*id="{re.escape(elem_id)}"[^>]*>)(.*?)(</tspan>)'
    return re.sub(pattern, lambda m: m.group(1) + new_val + m.group(3), svg, count=1)


def update_svg(filename: str, uptime_str: str, stats):
    with open(filename, "r", encoding="utf-8") as f:
        svg = f.read()

    uptime_visual_len = len(uptime_str) + (1 if "🎂" in uptime_str else 0)
    svg = replace_by_id(svg, "age_data", uptime_str)
    svg = replace_by_id(svg, "age_data_dots", dots_for(LINE_WIDTH, len(". Uptime:") + uptime_visual_len))

    if stats:
        repo_s = f"{stats['repos']:,}"
        contrib_s = f"{stats['contrib']:,}"
        star_s = f"{stats['stars']:,}"
        commit_s = f"{stats['commits']:,}"
        follower_s = f"{stats['followers']:,}"
        loc_net_s = f"{stats['loc_net']:,}"
        loc_add_s = f"{stats['loc_add']:,}"
        loc_del_s = f"{stats['loc_del']:,}"

        repo_fixed = len(". Repos:") + len(" {Contributed: ") + len("} ") + len(repo_s) + len(contrib_s)
        repo_dots = dots_for(PIPE_COL, repo_fixed)
        repo_left_len = repo_fixed + len(repo_dots)
        star_dots = dots_for(LINE_WIDTH, repo_left_len + len("| Stars:") + len(star_s))

        commit_fixed = len(". Commits:") + len(" ") + len(commit_s)
        commit_dots = dots_for(PIPE_COL, commit_fixed)
        commit_left_len = commit_fixed + len(commit_dots)
        follower_dots = dots_for(LINE_WIDTH, commit_left_len + len("| Followers:") + len(follower_s))

        loc_fixed = len(". Lines of Code:") + len(f"{loc_net_s} ( {loc_add_s}++, {loc_del_s}-- )")
        loc_dots = dots_for(LINE_WIDTH, loc_fixed)

        svg = replace_by_id(svg, "repo_data", repo_s)
        svg = replace_by_id(svg, "repo_data_dots", repo_dots)
        svg = replace_by_id(svg, "contrib_data", contrib_s)
        svg = replace_by_id(svg, "star_data", star_s)
        svg = replace_by_id(svg, "star_data_dots", star_dots)
        svg = replace_by_id(svg, "commit_data", commit_s)
        svg = replace_by_id(svg, "commit_data_dots", commit_dots)
        svg = replace_by_id(svg, "follower_data", follower_s)
        svg = replace_by_id(svg, "follower_data_dots", follower_dots)
        svg = replace_by_id(svg, "loc_data", loc_net_s)
        svg = replace_by_id(svg, "loc_data_dots", loc_dots)
        svg = replace_by_id(svg, "loc_add", loc_add_s)
        svg = replace_by_id(svg, "loc_del", loc_del_s)

    with open(filename, "w", encoding="utf-8") as f:
        f.write(svg)


def main():
    uptime_str = calc_uptime(BIRTHDAY)
    stats = fetch_github_stats()
    print("Uptime:", uptime_str)
    print("Stats:", stats)

    for fn in ["dark_mode.svg", "light_mode.svg"]:
        update_svg(fn, uptime_str, stats)

    # Update cache-buster in README.md so GitHub CDN refreshes immediately
    today_tag = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime("%Y%m%d")
    with open("README.md", "r", encoding="utf-8") as f:
        readme = f.read()
    readme = re.sub(r'(\.(?:svg))\?v=[^"]+', rf'\1?v={today_tag}', readme)
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(readme)


if __name__ == "__main__":
    main()

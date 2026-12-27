"""Rule-based customer experiments selected from first-party observations."""
def ideas(profile, days, target):
    proposals = []

    def add(title, basis, action, measure, link, button):
        proposals.append(dict(title=title, basis=basis, action=action, measure=measure, link=link, button=button))

    if not profile.get("hours") or not profile.get("phone"):
        missing = " and ".join(k for k in ("hours", "phone") if not profile.get(k))
        add("Make visits easier to plan", f"Your workspace is missing {missing}.",
            "Confirm those details and check that customers can see them on your public listing.",
            "Compare calls and visits on matching weekdays before and after the update.",
            "/merchant.html#listing", "Check listing")
    if len(days) >= 2:
        a,b = days[:2]
        basis = f"Visits went from {b['visits']} on {b['day']} to {a['visits']} on {a['day']}."
        if a["visits"] < b["visits"]:
            add("Find out what stopped a visit", basis, "Ask customers who call what would make a visit easier. Group responses without names.",
                "Count recurring obstacles over seven days and compare visits by weekday.",
                "/merchant.html#reviews", "Review feedback")
        else:
            add("Test a reason to return", basis, "Invite buyers to request a restock reminder at checkout. Ask for consent before contacting anyone.",
                "Track accepted invitations and repeat visits separately for a week.",
                "/merchant.html#performance", "Track visits")
    if days and days[0]["views"] and not days[0]["calls"]:
        add("Test a clearer call to action", f"{days[0]['views']} views and zero calls on {days[0]['day']}.",
            "Check the published phone number on a mobile device. Try one clearer booking instruction.",
            "Compare calls per 100 views on matching days.", "/merchant.html#listing", "Review listing")
    if len(days) < 7:
        add("Build a customer baseline", f"You have {len(days)} recorded days.",
            "Record views, calls, visits and units sold for seven consecutive days. Keep unknown units blank.",
            "Look for changes in visits on the same weekday next week.",
            "/merchant.html#performance", "Record a day")
    if target and target["stats"]["shortage"]:
        add("Prevent a wasted trip", f"The approved plan has a modeled shortage of {target['stats']['shortage']} units.",
            "Offer a waitlist before promising availability. Test a smaller order size in the lab.",
            "Count requests you can fulfill without a stockout.", "/twin.html#inventory", "Test inventory")
    add("Turn feedback into a service test", "Customer comments can reveal friction that sales figures miss.",
        "Check anonymized feedback for a recurring issue. Change one service step for a week.",
        "Compare mentions per ten reviews before and after.", "/merchant.html#reviews", "Check review themes")
    add("Test an affordable bundle", "A price experiment can be modeled before launch.",
        "Enter your costs and expected units for a small bundle and compare it with today's offer.",
        "Check contribution and downside profit before deciding.", "/twin.html#pricing", "Compare prices")
    return proposals

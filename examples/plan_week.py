"""Plan one week from a request and save the result."""
from weekplate import Profile, WeekPlanner

profile = Profile(sex="F", age=34, height_cm=163, weight_kg=62, goal="weight_loss",
                  template="CN-2022")
request = ("想减点肥。这周不吃乳制品，酸奶可以。工作日中午要带饭。"
           "鸡肉别太频繁。周六晚上有朋友来，丰盛点。别放香菜。")

result = WeekPlanner().plan(profile, request)
print(result.to_text())
print("guideline ok:", result.report["guideline_ok"], " request ok:", result.report["request_hard_ok"])
for q in result.questions:
    print("please clarify:", q["source_span"])

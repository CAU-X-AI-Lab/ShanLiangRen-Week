# 约束规范

## 字段

- `type`：exclusion、repetition_cap、inclusion、attribute_match、shared_meal、time_dependent、conditional、nutrition_goal、unresolved。
  - 例外不单列为一条约束，写在对应排除约束的 `exceptions` 里。
- `target`：形如 `{"kind": "ingredient" | "food_group" | "attribute" | "template", "value": 词表键}`。
- `scope`：`{"days": [0..6], "meals": [...]}`，0 为周一。"这周""本周""下周"都视为全周。
- `strength`：hard 或 soft。soft 必须有 `priority`（1 最重要，3 最不重要），hard 的 `priority` 为 null。
- `params`：
  - 上限：`{"unit": "days", "max": n}`，按天计；
  - 包含：`{"unit": "days", "min": n}`；
  - 属性：`{"mode": "all_dishes" | "at_least_one"}`。
- `source_span`：原文片段。事后更正类用 "……" 连接前后两句。
- `provenance`：stated（用户明说）或 inferred（由情境推断）。

## 硬约束与软约束

| 表达 | 判定 |
|---|---|
| 不吃、不要、不能有、别安排、过敏、一定要、至少、最多、不超过、要带饭、得带饭 | hard |
| 最好、尽量、希望、想多吃点、少吃点、别太频繁、别太……（如别太费事、别太油）、如果能……就更好 | soft，priority 2 |
| 附带"这个对我最重要""这点我比较在意""尽量一定做到" | soft，priority 1 |
| 附带"不强求""做不到也无所谓""做不到也行""能做到最好，做不到也行" | soft，priority 3 |
| 推断出的需求（例如"早上赶地铁"→ 早餐快手） | soft，priority 3，provenance = inferred |
| 词表外、无法编译的要求（例如"不要放香菜"），无论措辞多强 | unresolved，soft，priority 3，列入需向用户澄清 |
| 和孩子或老人一起吃 | shared_meal，soft，priority 2 |
| 周末丰盛、请客、某天清淡 | time_dependent，soft；丰盛为 priority 3，清淡为 priority 2 |

## 模糊数量的换算约定

| 表达 | 换算 |
|---|---|
| 不想天天吃 X、别每天都有 X、吃腻了别天天来 | repetition_cap，max 3 天，soft |
| X 少吃点、别太频繁、稍微控制 | repetition_cap，max 2 天，soft |
| 想多吃点 X、多安排些、多补点 | inclusion，min 3 天，soft |
| 每天都要 X | inclusion，min 7 天，hard |

## 其他规则

1. **事后更正**："这周不吃猪肉……哦对了，周三可以吃猪肉"标为一条 exclusion，作用范围去掉周三。
2. **例外**："不吃海鲜，虾可以"标为一条 exclusion（海鲜），`exceptions` 里写虾。
3. **营养目标**：减脂、增肌、维持体重、血压血脂血糖类，只映射到"模板/目标"，不写具体数值。
4. **词表外内容**：香菜、预算、菜系口味、厨具、购买渠道等标为 unresolved，并在 `params.note` 说明原因。
5. **上下级关系**：食材和食物组的包含关系见下文 MEMBERS。例如"不吃肉"覆盖红肉和鸡肉，但不覆盖鱼。
6. **提到"原菜单"的诉求，按字面含义标成独立约束**：不设原菜单。例如"这周已经吃到周三，之后不吃红肉"标为 exclusion（红肉），作用范围为周四到周日。没有原菜单就无法理解的诉求（如"明天中午跟晚上能互换一个菜吗"）标为 unresolved。
7. **具体菜名退到主要食材**：菜库为美国 FNDDS，没有中式菜名，所以点名的菜按主要食材标注。
   - 主要食材按菜名中的肉、蛋、豆制品、主菜蔬菜依次取，只取词表中有的项。例如葱爆羊肉 → 羊肉（lamb），番茄炒蛋 → 鸡蛋（egg），麻婆豆腐 → 豆腐（tofu），红烧茄子 → 茄子（eggplant）。
   - 约束类型和作用范围按原句确定。"周五要有葱爆羊肉"标为 inclusion（羊肉），范围是周五对应的餐；"别再排葱爆羊肉"标为 exclusion（羊肉）。排除一道菜退成排除整种食材会扩大原意，所以菜名排除一律标为 soft、priority 2；只有原句明确排除该食材本身（如"羊肉都别排"）时才标 hard。
   - 做法和口味（葱爆、红烧、清蒸等）另记一条 unresolved 软约束，priority 3，params.note 写 "other"。
   - 取不出词表内食材的菜名（如"杂蔬面""便当"），整句按 unresolved 处理，交由用户澄清。

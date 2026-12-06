# 人工校准包

仅把 blind_review.md 与 labels.template.jsonl 发给标注者。
private_key.json 包含来源方法与自动评分，留给评测程序，不能用于盲选。

所有 winner 初始为 null，没有生成或推测任何人工标签。填写后另存 labels.jsonl。
修改权重只使用 dev；validation 中的需求应留到冻结评分后检查。

当前不足两个独立需求，只是 pilot，不能据此验证跨需求泛化或校准出通用权重。

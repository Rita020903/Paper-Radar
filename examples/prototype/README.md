# Paper Radar · Team picks and subscriptions

[中文说明](README.zh-CN.md) · [Full application](../../README.md)

This early prototype explores two questions. How can a data collector, a processor and a customer apply the same paper? How should a reader’s interests and feedback change the order of the reading list?

## Try it

Open [index.html](index.html) from the repository and switch languages using **EN / 中文**. Keep the `radar/static/` folder with the prototype.

1. In **Team picks**, select a paper and switch between the three reader roles. The research summary stays fixed while the suggested actions change.
2. Open **My subscriptions**. Translation quality and model evaluation are selected by default. Click **Less like this** on the first paper and watch its position change.
3. Return to **Team picks** to see the original order. Switch back to your subscriptions and clear the topics to see the empty state.
4. Expand **Sample follow-up** to check the limits of the evidence. Open the original paper to verify the source.

## Ranking

A paper qualifies if any tag matches. Each matching tag adds one point. Each vote on a paper with the same main topic adds or subtracts one point. Only the most recent vote per paper counts. Ties follow the team order.

The four research summaries draw on public abstracts. Role suggestions and follow-ups are prewritten. Reloading resets the demo selections. Only publisher links leave this page. For live searches, saved subscriptions and evidence-linked discussions, run the full application.

## Sources

- [Ego4D · CVPR 2022](https://openaccess.thecvf.com/content/CVPR2022/papers/Grauman_Ego4D_Around_the_World_in_3000_Hours_of_Egocentric_Video_CVPR_2022_paper.pdf#page=1)
- [Experts, Errors, and Context · TACL 2021](https://aclanthology.org/2021.tacl-1.87/)
- [Beyond Accuracy · ACL 2020](https://aclanthology.org/2020.acl-main.442/)
- [Data Statements for Natural Language Processing · TACL 2018](https://aclanthology.org/Q18-1041/)

[Back to portfolio](https://github.com/Rita020903)

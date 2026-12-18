"""「Claudeにもっと聞く」:詰まった内容への解決案をClaude APIに聞く

.env に ANTHROPIC_API_KEY を書いたときだけ使える。キーがなければ画面にボタンは出ない。
"""
import json
import re


class AIUnavailable(Exception):
    pass


PROMPT = """あなたはハッカソンの技術メンターです。チーム開発で詰まっている内容に対して、解決につながりそうな技術・ライブラリ・手法を提案してください。
# チームの決定事項(技術スタック)
{decisions}
# チームが過去に解決したこと
{past}
# いま詰まっている内容
{problem}
次の形のJSONだけを返してください。日本語で、学生にもわかる言葉で。
{{"check":"まず最初に確認すること(1文)","causes":["考えられる原因(最大3つ、各1文)"],"solutions":[{{"tech":"技術・ライブラリ・手法の名前","how":"具体的に何をするか(1〜2文)"}}]}}
solutionsは3〜4個。"""


def ask_claude(api_key, model, problem, decisions, past):
    if not api_key:
        raise AIUnavailable("ANTHROPIC_API_KEY が設定されていません")
    try:
        import anthropic
    except ImportError as e:
        raise AIUnavailable("anthropic パッケージが入っていません(pip install anthropic)") from e

    prompt = PROMPT.format(
        decisions="\n".join(f"- {d}" for d in decisions) or "- (なし)",
        past="\n".join(f"- {p}" for p in past) or "- (なし)",
        problem=problem,
    )
    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model=model,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(getattr(b, "text", "") for b in message.content)
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError("JSONを読み取れませんでした")
    data = json.loads(match.group(0))
    solutions = [
        {
            "tech": str(solution.get("tech", "")),
            "how": str(solution.get("how", "")),
        }
        for solution in data.get("solutions", [])
        if isinstance(solution, dict)
    ][:4]
    return {
        "check": str(data.get("check", "")),
        "causes": [str(cause) for cause in data.get("causes", [])][:3],
        "solutions": solutions,
    }

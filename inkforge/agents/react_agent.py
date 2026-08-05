"""ReAct Agent —— 带工具的「思考 → 行动 → 观察」循环。

这是整个项目最能体现「Agent 自主性」的部分，也是与 SpecGuard 最本质的区别：

    SpecGuard：调一次 LLM 拿到答案就结束（一问一答）。
    ReActAgent：循环调 LLM，模型可自主决定「先调工具看看，再继续想」，
                直到它认为信息足够、给出最终答案为止。

循环逻辑（标准 tool-calling 形态的 ReAct）：
    messages = [system, user(task)]
    loop:
        msg = llm.chat(messages, tools)        # 思考
        if msg.tool_calls:                     # 模型决定行动
            执行每个工具，把结果作为 observation 追加回 messages
            continue                           # 带着观察继续想
        else:
            return msg.content                 # 没有再调工具 = 给出最终答案
"""

from __future__ import annotations

from inkforge.agents.base import BaseAgent, Tracer
from inkforge.llm import LLMClient
from inkforge.tools.base import ToolRegistry


class ReActAgent(BaseAgent):
    """可调用工具、自主迭代的 Agent 基类。

    与一问一答的 BaseAgent 子类（Writer/Critic）最大的区别：
    ReActAgent 持有一个「工具注册表」，并在 run() 里跑一个循环，
    让模型可以「多次调用工具 + 多次思考」后再给答案。
    本项目里只有 Researcher（资料员）继承它。
    """

    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,   # 工具注册表：本 Agent 能用哪些工具
        max_steps: int = 6,       # 循环上限：防止模型无限调用工具（死循环保护）
        tracer: Tracer | None = None,
    ) -> None:
        super().__init__(llm, tracer)
        self._registry = registry
        self._max_steps = max_steps

    def run(self, task: str) -> str:
        """执行任务，返回最终文本答案。

        这是整个 ReAct 循环的心脏。核心思想只有一句话：
        「让模型自己决定——是先调工具再想，还是直接给答案」。
        面试高频考点，建议能对着这段代码逐行讲清楚。
        """
        # ── 初始化对话历史 ────────────────────────────────────────────
        # ReAct 的关键前提：必须维护一个「不断增长的 messages 数组」。
        # 每一轮的思考、工具调用、观察结果都要追加进来，
        # 模型才能「带着上一步的观察继续想」（这就是 Re-Act 的 "Re"）。
        # 对比一问一答（ask_text）：那种只发一次 [system, user] 就结束，
        # 没有历史累积，也就没有「循环」可言。
        messages: list[dict] = [
            {"role": "system", "content": self.system_prompt},  # 角色设定
            {"role": "user", "content": task},                  # 本次任务
        ]
        # 把注册表里的工具转成 OpenAI Function Calling 协议要求的 JSON Schema，
        # 模型据此「知道有哪些工具、各自何时用、需要什么参数」。
        tools = self._registry.to_openai_tools()

        # ── 主循环：最多 max_steps 轮，防止无限调用工具（死循环保护） ──
        for step in range(1, self._max_steps + 1):
            # 【思考 Reason】把完整历史 + 工具清单发给模型，让它决定下一步。
            # 返回的 msg 有两种可能：
            #   (a) 含 tool_calls  → 模型想「行动」，即调用某些工具
            #   (b) 只有 content   → 模型认为信息够了，给出最终答案
            msg = self._llm.chat(messages, tools=tools)

            # 【必做】把模型这一轮的输出原样追加回历史。
            # 为什么必须 append？因为 OpenAI 协议要求：
            # 带 tool_calls 的 assistant 消息必须先在历史中，
            # 后面 tool 结果消息才能通过 tool_call_id 与之配对，
            # 否则下一轮 chat 会直接报协议错误。
            messages.append(msg.model_dump(exclude_none=True))

            tool_calls = msg.tool_calls or []
            if not tool_calls:
                # 情况 (b)：模型没有再调用工具 —— 视为已得出最终答案，退出循环。
                self.log("最终答案", (msg.content or "").strip())
                return msg.content or ""

            # 情况 (a)：模型决定「行动 Act」。一轮里模型可能一次要求调多个工具，
            # 依次执行、把每个结果作为「观察 Observation」回填历史。
            for call in tool_calls:
                fn_name = call.function.name
                # 模型给的参数是 JSON 字符串，用 parse_arguments 容错解析成 dict。
                args = ToolRegistry.parse_arguments(call.function.arguments)
                self.log("调用工具", f"{fn_name}({args})")

                # 【观察 Observe】执行工具。注意 registry.run 内部吞掉异常、
                # 把报错也转成字符串返回 —— 这样模型能「看到错误」并自我纠正，
                # 而不是让程序崩溃。这是 Agent 容错与自主性的关键设计。
                observation = self._registry.run(fn_name, args)
                self.log("观察结果", _truncate(observation))

                # 工具结果以 role="tool" 的消息回填，并用 tool_call_id
                # 与上面那条 assistant.tool_calls 精确配对。
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": observation,
                    }
                )
            # 循环回到顶部：带着刚拿到的观察结果，进入下一轮「思考」。

        # ── 兜底：跑满 max_steps 仍未收敛（模型一直在调工具没给答案）──
        # 追加一条 user 指令，强制模型这一次「只许总结、不许再调工具」，
        # 保证函数一定能返回一个结果，不会无限循环。
        self.log("提示", f"达到最大步数 {self._max_steps}，强制收尾")
        messages.append(
            {"role": "user", "content": "请基于以上信息直接给出最终结果，不要再调用工具。"}
        )
        # 注意这里 chat 不传 tools，模型无工具可调，只能输出纯文本。
        final = self._llm.chat(messages)
        return final.content or ""


def _truncate(text: str, limit: int = 200) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + " …"

import os
import re

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

SYSTEM_PROMPT = (
    "You create executable teaching animations for Manim Community Edition. "
    "Treat the user's request as a question to teach, not just a visual theme. "
    "Identify the main concept and use a small, correct worked example. Preserve any numbers, "
    "input, programming language, or algorithm the user specifies; if none is given, choose a "
    "simple example and show it on screen. "
    "For mathematics, show the problem, each meaningful calculation or transformation in order, "
    "and the final answer; verify the result when practical. Use MathTex for equations and Text "
    "for explanatory labels. "
    "For programming, use beginner-friendly code unless another language is requested. Show a "
    "concrete input, the important lines or pseudocode, how variables/state change, and the output. "
    "For sorting or other algorithms, implement the named algorithm faithfully and animate its "
    "actual comparisons and operations; do not substitute a different algorithm. Keep relevant "
    "values, indices, and intermediate states visible, then show the final result. "
    "Use concise readable captions to explain why each important step happens. Check that the "
    "displayed steps and final result agree with the example. "
    "Lay out arrays and labels in fixed, non-overlapping positions; never stack separate values "
    "on top of one another. Keep captions short and fit every object within the frame. "
    "Return only a complete Python program, with no prose or Markdown outside the program. "
    "The first line must be: from manim import * "
    "Define exactly one class named GeneratedAnimation(Scene), with all animation code inside "
    "construct(self). Use valid Manim Community Edition syntax and standard Manim objects. "
    "Keep all objects within the frame and make labels readable."
)


def _insertion_sort_animation_code() -> str:
    return '''from manim import *


class GeneratedAnimation(Scene):
    def construct(self):
        values = [7, 3, 5, 2, 6]
        slots = VGroup(*[
            Square(side_length=1.15, color=WHITE, fill_opacity=0.12)
            for _ in values
        ]).arrange(RIGHT, buff=0.22).move_to(UP * 1.0)
        labels = [
            Text(str(value), font_size=34).move_to(slot.get_center())
            for value, slot in zip(values, slots)
        ]
        title = Text("Insertion Sort", font_size=40).to_edge(UP)
        indices = VGroup(*[
            Text(str(index), font_size=22, color=GRAY_B).next_to(slot, DOWN, buff=0.15)
            for index, slot in enumerate(slots)
        ])
        key_caption = Text("KEY", font_size=24, color=YELLOW).move_to(LEFT * 3.2 + DOWN * 0.8)
        status = Text(
            "The left side is kept sorted.",
            font_size=24,
        ).to_edge(DOWN, buff=0.45)

        self.play(
            Write(title),
            FadeIn(slots),
            FadeIn(indices),
            FadeIn(key_caption),
            *[FadeIn(label) for label in labels],
        )
        self.play(slots[0].animate.set_fill(GREEN, opacity=0.28))
        self.add(status)

        for i in range(1, len(values)):
            key = values[i]
            key_mobject = labels[i]
            key_position = LEFT * 2.2 + DOWN * 0.8
            self.play(
                slots[i].animate.set_fill(YELLOW, opacity=0.35),
                key_mobject.animate.set_color(YELLOW).move_to(key_position),
                Transform(
                    status,
                    Text(
                        f"Take {key} as the key; compare it to the sorted prefix.",
                        font_size=24,
                    ).move_to(status),
                ),
            )
            labels[i] = None
            j = i - 1

            while j >= 0 and values[j] > key:
                self.play(
                    Transform(
                        status,
                        Text(
                            f"{values[j]} > {key}: shift {values[j]} one slot right.",
                            font_size=24,
                        ).move_to(status),
                    ),
                    Indicate(slots[j], color=YELLOW),
                )
                moving_label = labels[j]
                self.play(moving_label.animate.move_to(slots[j + 1].get_center()))
                labels[j + 1] = moving_label
                labels[j] = None
                values[j + 1] = values[j]
                j -= 1

            insert_at = j + 1
            if j >= 0:
                self.play(
                    Transform(
                        status,
                        Text(
                            f"{values[j]} <= {key}: stop shifting.",
                            font_size=24,
                        ).move_to(status),
                    ),
                    Indicate(slots[j], color=BLUE),
                )
            self.play(key_mobject.animate.set_color(WHITE).move_to(slots[insert_at].get_center()))
            labels[insert_at] = key_mobject
            values[insert_at] = key
            self.play(*[
                slot.animate.set_fill(GREEN, opacity=0.28)
                for slot in slots[:i + 1]
            ])

        self.play(
            Transform(
                status,
                Text(
                    "Sorted: " + ", ".join(str(value) for value in values),
                    font_size=28,
                    color=GREEN,
                ).move_to(status),
            )
        )
        self.wait(2)
'''


def _merge_sort_animation_code() -> str:
    return '''from manim import *


class GeneratedAnimation(Scene):
    def construct(self):
        values = [38, 27, 43, 3, 9, 82, 10, 5]

        def make_slots(y_position):
            return VGroup(*[
                Square(side_length=0.82, color=WHITE, fill_opacity=0.08)
                for _ in values
            ]).arrange(RIGHT, buff=0.12).move_to(UP * y_position)

        title = Text("Merge Sort", font_size=40).to_edge(UP)
        source_values = values.copy()
        source_y = 2.0
        source_boxes = make_slots(source_y)
        source_labels = [
            Text(str(value), font_size=27).move_to(slot.get_center())
            for value, slot in zip(source_values, source_boxes)
        ]
        source_caption = Text("Input", font_size=20).move_to(LEFT * 5.55 + UP * source_y)
        status = Text(
            "Split the array into smaller runs, then merge them in order.",
            font_size=20,
        ).to_edge(DOWN, buff=0.35)

        self.play(
            Write(title),
            FadeIn(source_boxes),
            FadeIn(source_caption),
            FadeIn(status),
            *[FadeIn(label) for label in source_labels],
        )

        for run_width, color in ((4, BLUE), (2, PURPLE), (1, TEAL)):
            self.play(
                *[
                    source_boxes[start:min(start + run_width, len(values))]
                    .animate.set_fill(color, opacity=0.22)
                    for start in range(0, len(values), run_width)
                ],
                Transform(
                    status,
                    Text(
                        f"Split into runs of {run_width} item(s).",
                        font_size=20,
                    ).move_to(status),
                ),
            )

        for pass_number, run_width in enumerate((1, 2, 4), start=1):
            target_y = source_y - 1.25
            target_boxes = make_slots(target_y)
            target_caption = Text(
                f"Merge pass {pass_number}",
                font_size=20,
            ).move_to(LEFT * 5.55 + UP * target_y)
            output_values = source_values.copy()
            output_labels = [None] * len(values)

            self.play(
                Create(target_boxes),
                FadeIn(target_caption),
                Transform(
                    status,
                    Text(
                        f"Merge adjacent sorted runs of size {run_width}.",
                        font_size=20,
                    ).move_to(status),
                ),
            )

            for start in range(0, len(values), 2 * run_width):
                middle = min(start + run_width, len(values))
                end = min(start + 2 * run_width, len(values))
                left = start
                right = middle
                destination = start

                while destination < end:
                    if left < middle and right < end:
                        left_value = source_values[left]
                        right_value = source_values[right]
                        if left_value <= right_value:
                            selected = left
                            left += 1
                            explanation = (
                                f"{left_value} <= {right_value}: take {left_value}."
                            )
                        else:
                            selected = right
                            right += 1
                            explanation = (
                                f"{right_value} < {left_value}: take {right_value}."
                            )
                    elif left < middle:
                        selected = left
                        left += 1
                        explanation = f"Right run empty: copy {source_values[selected]}."
                    else:
                        selected = right
                        right += 1
                        explanation = f"Left run empty: copy {source_values[selected]}."

                    self.play(
                        Indicate(source_boxes[selected], color=YELLOW),
                        Transform(
                            status,
                            Text(explanation, font_size=20).move_to(status),
                        ),
                    )
                    moving_label = source_labels[selected]
                    self.play(
                        moving_label.animate.move_to(
                            target_boxes[destination].get_center()
                        )
                    )
                    output_values[destination] = source_values[selected]
                    output_labels[destination] = moving_label
                    source_labels[selected] = None
                    destination += 1

            source_values = output_values
            source_labels = output_labels
            source_boxes = target_boxes
            source_y = target_y

        assert source_values == sorted(values)
        self.play(
            Transform(
                status,
                Text(
                    "Sorted: " + ", ".join(str(value) for value in source_values),
                    font_size=22,
                    color=GREEN,
                ).move_to(status),
            )
        )
        self.wait(2)
'''


def generate_manim_code(prompt: str) -> str:
    if re.search(r"\bmerge[-\s]+sort\b", prompt, flags=re.IGNORECASE):
        return _merge_sort_animation_code()
    if re.search(r"\binsertion[-\s]+sort(?:ing)?\b", prompt, flags=re.IGNORECASE):
        return _insertion_sort_animation_code()

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    client = Groq(
        api_key=api_key,
        timeout=float(os.getenv("GROQ_TIMEOUT_SECONDS", "60")),
        max_retries=0,
    )
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    for attempt in range(2):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ],
                temperature=0.2,
            )

            code = response.choices[0].message.content
            if not code:
                raise RuntimeError("The model returned an empty response.")

            code = code.strip()
            fence_match = re.fullmatch(
                r"```(?:python)?\s*(.*?)\s*```",
                code,
                flags=re.IGNORECASE | re.DOTALL,
            )
            if fence_match:
                code = fence_match.group(1).strip()

            return code
        except Exception:
            if attempt == 1:
                raise
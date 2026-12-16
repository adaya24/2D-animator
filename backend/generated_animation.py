from manim import *

class GeneratedAnimation(Scene):
    def construct(self):
        # Define the initial array
        array = [5, 2, 8, 1, 4]
        n = len(array)

        # Create visual squares with numbers
        squares = VGroup()
        for i, val in enumerate(array):
            square = Square(side_length=1, color=WHITE, fill_opacity=0.5)
            number = Text(str(val), font_size=36)
            group = VGroup(square, number).arrange(DOWN, buff=0.1)
            squares.add(group)

        squares.arrange(RIGHT, buff=0.5).to_edge(UP)

        # Add label for the array
        array_label = Text("Array:", font_size=36).next_to(squares, LEFT, buff=0.5)
        self.play(FadeIn(array_label), FadeIn(squares))
        self.wait(1)

        # Bubble sort animation
        for i in range(n - 1):
            # Show pass label
            pass_label = Text(f"Pass {i + 1}", font_size=30, color=YELLOW).to_edge(DOWN)
            self.play(FadeIn(pass_label))
            self.wait(0.5)

            for j in range(n - i - 1):
                # Highlight the two elements being compared
                left = squares[j]
                right = squares[j + 1]
                self.play(left[0].animate.set_color(YELLOW), right[0].animate.set_color(YELLOW))
                self.wait(0.5)

                # Compare values
                if array[j] > array[j + 1]:
                    # Swap the values in the data list
                    array[j], array[j + 1] = array[j + 1], array[j]

                    # Animate the swap of the visual squares
                    left_target = left.copy().move_to(right.get_center())
                    right_target = right.copy().move_to(left.get_center())

                    self.play(
                        left.animate.move_to(right.get_center()),
                        right.animate.move_to(left.get_center())
                    )
                    # Update the squares group order
                    squares[j], squares[j + 1] = squares[j + 1], squares[j]

                # Unhighlight after comparison
                self.play(left[0].animate.set_color(WHITE), right[0].animate.set_color(WHITE))
                self.wait(0.3)

            # Mark the last sorted element
            sorted_elem = squares[n - i - 1]
            self.play(sorted_elem[0].animate.set_color(GREEN))
            self.wait(0.5)
            self.play(FadeOut(pass_label))

        # Mark the first element as sorted after final pass
        self.play(squares[0][0].animate.set_color(GREEN))
        self.wait(1)

        # Final message
        done_text = Text("Array Sorted!", font_size=36, color=GREEN).to_edge(DOWN)
        self.play(FadeIn(done_text))
        self.wait(2)
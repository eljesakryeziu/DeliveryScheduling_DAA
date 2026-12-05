import sys

from .cli import main as delivery_main


def main():
    arguments = sys.argv[1:]

    if arguments[:1] == ["solve-340"]:
        from solve_340 import main as solve_340_main

        solve_340_main(arguments[1:])
        return

    if arguments[:1] == ["esa-score"]:
        from .esa_score import main as esa_score_main

        esa_score_main(arguments[1:])
        return

    delivery_main()


if __name__ == "__main__":
    main()

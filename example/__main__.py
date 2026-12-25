import os

os.environ["PERSONA_DEMO"] = "1"
if __name__ == "__main__":
    from example.cli import run

    run()

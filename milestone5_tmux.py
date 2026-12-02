"""Rehearse Milestone 5 suspension and automatic recovery in tmux."""

import milestone4_tmux as rehearsal


if __name__ == "__main__":
    rehearsal.SESSION = "brds-m5"
    original_start = rehearsal.start
    rehearsal.start = lambda mode: original_start(mode, auto_resume=True)
    rehearsal.main()

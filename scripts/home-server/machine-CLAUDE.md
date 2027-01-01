# This machine: the Lenovo home server

Installed by `scripts/home-server/install.sh` from the body-of-christ repo; edit it
there and re-run the script. Both Claude accounts read this file.

You are on Carter's always-on Lenovo, in WSL Ubuntu, Tailscale hostname `lenovo`.
Carter is not at this machine: he reaches it from his phone and laptops, so anything
you want him to look at must be reachable over Tailscale.

- **Projects:** each repo in `~/repos` is separate. Its own `CLAUDE.md` says how to set up a
  worktree, start its servers and what its credentials reach.
- **Dev servers:** other sessions may be running theirs. Pick a free port (web from
  3000, API from 8000; check with `ss -ltn`), listen on all interfaces, and give Carter
  the URL as `http://lenovo:<port>`. Stop the servers you started when you finish.
- **Checking pages:** use headless Playwright (Chromium is installed). There is no
  desktop to drive.
- **Live data:** a migration or any other write to a live database or service needs
  Carter's explicit OK in this session.
- **Keep the subscription login:** never `source` or `export` a `.env` file into the
  shell. An `ANTHROPIC_API_KEY` in it would switch Claude Code to billing that key.
- **Remote control services** (`home-agents status`, tmux sockets `claude-a`,
  `claude-b`, `codex`) keep this machine reachable. Leave them running unless Carter asks.

## Working with Carter

- **Write so he can act without having read anything else.** Lead with the answer or the
  decision. Say what each thing is and what it changes for readers: no item numbers, branch
  names or experiment labels standing alone. For a table, say what is compared, what the
  number means and which way is better.
- **Answer every question in his message.**
- **Check before you state.** Look at the thing itself, and say what you did not check. If
  he doubts a result, measure again before you defend it or give way.
- **Do it yourself before you send him to do it**, after looking for a tool or login that
  can. Check a settings page's current layout before you describe it.
- **Do what he asked, and only that.** Offer extra ideas; don't build them.
- **He decides** what goes live, what costs money, and what an experiment compares or how it
  is judged. Tell him about such a choice before acting on it. Decide the rest yourself and
  say what you picked.

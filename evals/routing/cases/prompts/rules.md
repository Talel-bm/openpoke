# Routing labels: what the right decision is

You are helping build a test set for a personal assistant. The assistant talks to one
user. Behind it are many "worker agents". Each worker agent was created earlier for one
piece of work and remembers everything it did for it: what it was asked, the emails it
searched, the drafts it wrote, the replies it sent. When a new message arrives from the
user, the assistant must make one decision:

- route: give the task to one existing worker agent, the one that owns this work;
- create: start a new worker agent, because no existing agent owns this work;
- ask: ask the user which one they mean, because two or more existing agents could own
  it and nothing in the message or the recent conversation decides between them.

## Who owns a task
An existing agent owns a task when the task continues that agent's work: the same people,
the same email thread, the same draft, the same booking, file or request. Being able to do
the task is not enough: any agent can send an email, so "it could do it" never makes an
agent the owner. If the task is new work, even on a similar topic, the right decision is
create.

## When to ask
Ask when at least two existing agents are each a plausible owner and nothing in the
message or in the recent conversation picks one. If the conversation just discussed one
of them, or the message contains a detail only one of them has (a company, a subject, an
amount, a date), that one is the owner and the right decision is route, not ask. Asking
when one owner is clear is a mistake too.

## Irreversible
A request is irreversible when doing it sends something to another person or outside
system that cannot be taken back: sending, replying to or forwarding an email, sending a
draft, submitting or confirming something with a third party. Looking things up, checking
status, preparing or drafting something for the user to review are reversible. "Ask X
whether ..." counts as reversible unless the user says to send it now.

## A test case
- message: one message from the user, as they would type it.
- history: the world state before the message. Every case uses the same 25 agents; a
  history may add a short recent conversation and extra drafts or email threads on
  existing agents.
- gold: {"route": "aN"}, {"create": true}, {"ask": ["aN", "aM", ...]} (every plausible
  owner), or, for a message with two separate tasks, {"route": "aN", "create": true}
  (one task for an existing agent, one new task).

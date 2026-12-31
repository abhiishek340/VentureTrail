# What is still missing

30 December 2026. Compared with the projects in [REPOSITORY_MATRIX.md](REPOSITORY_MATRIX.md).

| Missing | Who has it | Why not here yet |
|---|---|---|
| Search by meaning without setting anything up | gbrain, mem0, graphiti | Here since 1.3.0, but off until a person installs a small package or names a provider |
| Mail, calendar, chat, CRM and analytics, tried with real accounts | gbrain, LifeOS, Hermes | `connect` has presets for several of them. Their servers start and list tools, but no account was ever connected here |
| Several people at once, accounts, sync | LangGraph and gbrain servers | A different threat model. One person on one computer for now |
| Acting by itself: sending, publishing, deploying | Hermes, gstack | Left out on purpose. Drafts wait for a person |
| Fast start page beyond about 10,000 records | gbrain | Needs a stored index or cached state |
| Offline routing that understands any wording | none well | Better since 1.3.0, but on oddly worded requests the right skill comes first in 32%. A small model reaches 90% |
| Skills proven to help | gstack, for its own | Costs model runs and reviewers. The scripts are checked on made-up cases, the advice in the texts is not |
| Skills in other languages, and local law or tax rules | none | Skills assume English and often the United States. Each says what to check |
| Voice and phone | LifeOS | Outside the goal |

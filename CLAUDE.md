# Working rules for Claude

## Branches
- One branch per piece of work. Each new piece of work (for example "Stage 8") gets its own branch, created from the latest `main`.
- When the work is done, merge it into `main`, push `main`, then delete the branch, both on GitHub and locally.
- Don't leave finished branches lying around. Only the branch for the work in progress should exist alongside `main`.

## One session at a time
- Never have two sessions working on the same files at once.
- Before starting, check for other unmerged branches. If one touches the files this work needs, stop and tell the user. Don't start until that branch is merged.

## Pull requests
- If the user opens a pull request before the work is ready, ask them why before carrying on with it, in case it was a mistake.

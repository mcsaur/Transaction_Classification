# Security

This program handles bank data, so reports about security and privacy are very welcome.

## Report a problem

**Please do not open a public issue.** Use the private form instead: [Report a vulnerability](https://github.com/mcsaur/Transaction_Classification/security/advisories/new). Only the maintainer can read it. You need a GitHub account.

Helpful details:

- What someone could do with the problem, and what they need for it
- The steps to see it, with your operating system and browser
- The version or commit you used

**Never include real bank data,** not even one row or a screenshot. Invent an example that shows the same problem.

## What happens next

One person maintains this project in their free time. You can expect a first answer within a week. When the problem is confirmed, it is fixed before the details are published, and you are named in the advisory if you like. There is no reward program.

## Supported versions

There is no release yet. Fixes go to the `main` branch. After the first release, only the newest version will get fixes.

## What counts

The program is meant to run only on your own computer and to forget your transactions when you finish. These are examples of real problems:

- Another website, program or computer can read the open transactions or change something.
- Transactions, account numbers or settings end up in a log, a temporary file or on the internet.
- A bank file, profile or rule file can run code or read other files.
- An exported file can run a formula when it is opened in a spreadsheet.

Someone who already controls your computer or your user account can read everything you can. The program cannot protect against that. The [Security and Privacy Design](docs/Transaction_Classification_Security_and_Privacy_Design.md) describes the protection and its limits.

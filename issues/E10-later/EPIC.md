# E10 Later: hosting and apps

- **Status:** Backlog
- **Depends on:** E09

## Delivery

Follow the [app roadmap](../ROADMAP.md). Every user-facing change includes the signed-in screen, typed client and real service in the same PR. Start the frontend and backend from the same revision against a migrated database. Exercise the feature from the site at 1280 and 390 px, including a refusal and recovery. Reload to verify persisted changes, or inspect the downloaded bytes for exports. Record both journeys, inspect the recordings for readable results and link them in the PR. Disclose any seeded records. Swagger, mocks and isolated harnesses can supplement the evidence. They cannot establish that the site works.

## Outcome

The path beyond v1 is written down so it is not lost. None of this is v1.

## Stories

| ID | Story | Depends on | Status |
|---|---|---|---|
| [E10-S01](E10-S01-hosting-droplet.md) | Host on a DigitalOcean Droplet | None | Backlog |
| [E10-S02](E10-S02-s3-blob-adapter.md) | Move file bytes to object storage | None | Backlog |
| [E10-S03](E10-S03-real-email.md) | Email: sending, password reset and verification | None | Backlog |
| [E10-S04](E10-S04-desktop-app.md) | Desktop app wrapper | E10-S01 | Backlog |
| [E10-S05](E10-S05-mobile-app.md) | Mobile app | E10-S01 | Backlog |
| [E10-S06](E10-S06-file-preview.md) | File preview | None | Backlog |
| [E10-S07](E10-S07-folder-copy.md) | Copy folders | None | Backlog |
| [E10-S08](E10-S08-more-account-settings.md) | More account settings | E10-S03 | Backlog |
| [E10-S09](E10-S09-privacy-and-terms.md) | Privacy policy and terms | E10-S01 | Backlog |

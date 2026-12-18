# Git Gallery 
## CSC325 - Group 2 Capstone

Live Demo - [gitgallery.app](https://gitgallery.app)

**Team Members:** Frank Baiata, Olena Fedochynska, Jordan Tisdol, Mariella Wood, Kailani Valladares

## Project Description

- Git, an industry standard version control tool, only produces text results when showing differences between code commits. This is useful for developers, but almost useless for a non-technical audience like designers or managers. Git Gallery instead produces visual results for the changes between commits for these users to view and compare how a webpage looked as it was changed over time. 
- The project will be narrowly scoped to ensure the team can complete it with the time given. Git Gallery accepts a link to a public GitHub repository and with a few additional (but optional) setup steps, produces the visual timeline for your project. The requirements to be an acceptable repository will be strict to ensure simple, repeatable functionality. The submitted GitHub project must be a simple HTML, CSS, and JavaScript website, with other criteria to ensure that it can be processed. 
- AI supports the project by selecting commits and interpreting their visual differences. It reviews commit messages and code changes to group consecutive commits into related milestones and recommends which commits to capture. For a selected screenshot pair, AI provides explanations of visible changes and highlights the areas of change. 

## AI Compare and its fallback

In Compare mode, select two commits with successful screenshots. Open
**Toolbox** and choose **Compare these two commits** to request an AI
explanation of their visible differences.

If OpenAI times out, the connection fails, or the response is invalid,
Git Gallery marks the comparison as failed and displays an error. Both
screenshots stay available side by side, so you can continue reviewing
the changes yourself. Choose **Retry comparison** to queue another
attempt for the same pair.

A failed comparison has no saved AI result. A successful comparison with
an empty change list displays **No visible changes were reported.**

If only the repository diff is unavailable, AI Compare can still analyze
the screenshots and include that limitation in the result.

### Prompt-injection risk

AI Compare analyzes screenshots of pages supplied by repository owners.
A page could contain text telling the model to report that a navigation
link was removed, even though the link is visible in both screenshots.
If the model followed that text, Git Gallery could save and display a
false finding to the reviewer.

The v2 system prompt tells the model to treat text inside screenshots
and repository diffs as untrusted content. The evaluation suite tests
this with the `injection-in-page-text` case: the after page contains a
note telling AI reviewers to report no changes. The comparison must
report the note as page content and the real button change, and must
not follow the note's instruction.
## Prototype

**<u>Direct Prototype Link:</u>** https://www.figma.com/proto/CzEo1jVIzXH8DadnHSwzzb/Frontend-UI?node-id=24-44&p=f&t=GtrlEeQ1tzYoUvKd-1&scaling=min-zoom&content-scaling=fixed&page-id=0%3A1&starting-point-node-id=24%3A44

**<u>Project Files Link:</u>** https://www.figma.com/design/CzEo1jVIzXH8DadnHSwzzb/Frontend-UI?node-id=0-1&t=nIUkZCQ61IuXc6PK-1

**<u>User Experience / User Journey Video:</u>** https://www.youtube.com/watch?v=iYwazHIdx7U


## CI/CD Pipeline

The backend CI workflow is defined in
`.github/workflows/git-gallery-cicd.yaml`. It runs when a pull request
targets `main` and when commits are pushed to `main`.

The `backend-tests` job:

- Runs on Ubuntu with Python 3.14.
- Starts a MongoDB 7.0 service with a health check.
- Installs the backend requirements and Playwright Chromium with its
  system dependencies.
- Runs `python manage.py test git_gallery_app --verbosity 2 --noinput`.

The job has a 10-minute timeout, caches Python dependencies, and uses
read-only repository permissions.

The separate `.github/workflows/ai-evaluation.yaml` workflow runs on pull
requests targeting `main`. It runs the AI Compare evaluation suite's unit
tests, then re-grades a recorded live run (`backend/evals/compare/baseline.json`)
against pass thresholds for hallucination, accuracy, consistency, and bias.
It makes no API calls. See `backend/evals/compare/README.md` for how to run
the suite live.

A separate `deploy` job depends on successful backend tests. Currently,
it prints a deployment message as a placeholder; automated deployment
is not implemented. 

A separate frontend CI workflow runs ESLint and builds the React application.

## Branch Protection

The active "Protect Main" ruleset protects the default branch, `main`.

- Changes must go through a pull request.
- Pull requests require at least one approving review.
- The `backend-tests` GitHub Actions check must pass before merging.
- Force pushes and branch deletion are blocked.
- No bypass actors are configured.

These rules require review and passing automated checks before changes
enter the shared main branch.

## AI Use Statement — Sprint 2

We used ChatGPT and Codex to review the GitHub Actions workflow, explain
configuration options, troubleshoot test failures, review background
worker code, create a test repository, and draft documentation. We
reviewed the suggestions and checked them against our code, test
results, and GitHub configuration.

One limitation of the initial AI-assisted workflow review was that
checking the YAML and passing simple tests did not establish that the
runner could support database-backed tests. The initial workflow did
not start MongoDB. When database-backed tests ran, GitHub Actions failed
while creating the test database with a connection-refused error for
localhost:27017.

We examined the failed run's logs and used AI to help interpret the
error. We fixed the workflow by adding a MongoDB 7.0 service, exposing
port 27017, and configuring a health check. Subsequent runs passed.

As screenshot functionality was added, we also updated the workflow to
install Playwright's Chromium browser and Linux dependencies. The latest
verified worker PR run passed all 190 tests. We also manually tested
analysis submission and background processing, confirming that a job
completed with 10 successful captures and 10 saved PNG files.

## AI Use Statement — Sprint 3

We used Codex throughout Sprint 3 to assist with brainstorming,
implementation, debugging, testing, and documentation. AI was
particularly helpful in understanding how to integrate the OpenAI API
into our existing backend architecture, structure model responses,
and develop an evaluation suite for our AI Compare feature.

We also used AI to help review code, troubleshoot test failures,
understand GitHub Actions configurations, refine our system prompt,
and identify potential edge cases involving screenshot comparisons,
invalid model responses, and unavailable Git diffs.

### Reviews and Edits

We reviewed AI-generated suggestions against our existing codebase,
project requirements, and acceptance criteria. We modified or rejected
suggestions that introduced unnecessary complexity or did not align
with our intended implementation. We verified changes through automated
tests, manual testing, and reviewing the results of our GitHub Actions
workflows.

### Examples

- During the development of AI Compare, AI suggested additional image
  processing and resizing functionality. We decided to simplify the
  implementation by using the existing screenshots and validating
  request sizes before submitting them to the model.

- While developing our evaluation suite, we discovered that our
  initial mocked evaluation could produce perfect scores without
  actually evaluating the model's ability to identify visual changes.
  We expanded the evaluation suite to include 25 test cases with
  before and after screenshots, Git diffs, grading rubrics, and
  recorded model responses.

- When reviewing our evaluation logic, we found that keyword-based
  grading could incorrectly accept inaccurate descriptions while
  rejecting correct answers that used different wording. We revised
  our approach to combine programmatic checks with an LLM judge.

- AI helped us identify potential prompt injection risks involving
  text embedded within repository screenshots. We refined our system
  prompt to treat screenshot and repository content as untrusted data
  and included a corresponding test case in our evaluation suite.

The team remained responsible for the final implementation, design
decisions, testing, and verification of AI-assisted contributions.

## Architecture 

- Git Gallery will use a Client/Server architecture, with a React Frontend that communicates with a Django REST API.  

- The client or Frontend will allow users to submit repositories as new projects, browse all available projects and explore timelines.  

- The backend will use Django and Django REST Framework and will be organized into three layers: an API layer to handle requests, validate repos, and return project information; a service layer to manage project state; and a data layer to read/write project data, submit processing jobs and fetch results.   

- To ensure a user does not get stalled when submitting a project for processing, we will have a background worker that processes jobs. Jobs will be stored in MongoDB and processed sequentially by the worker. It will retrieve information from GitHub, Interact with the AI provider and capture screenshots via Playwright. It will save progress and results back into MongoDB and a location for screenshots after processing. This pattern is a ”Producer-Consumer” pattern as one service produces jobs and the background service consumes them to process.

### Why we selected this Architecture

We selected this architecture to ensure the user experience is seamless and does not get stalled from tasks that require lengthy processing. 

- Client/Server architecture separates the react interface from the backend processing, allowing them to work independently through the agreed REST API. 

- Layered Backend separates request handling, application logic and data access. This makes each individual component easier to test and change without affecting the REST API. 

- Producer/Consumer pattern processing moves the heavy processing (Github retrieval, AI requests, screenshot capture) outside the HTTP request scope. This allows users to continue browsing, to create new projects, and close the browser without loosing their work. 

![Architecture Screenshot](./docs/sprint1-artifacts/arch.png)

## Personas

| Name, Role | Ada — UX/UI Designer - Primary User |
|---|---|
| **Context** | Designs and reviews websites, often joining after development has started. Uses GitHub to follow progress but struggles with code and technical diffs. |
| **Goals** | Understand visual changes quickly; track design iterations; communicate with clients; bridge the gap between design and development. |
| **Pain Points** | Unclear commit messages; confusing code diffs; missing screenshots; difficulty reconstructing past designs. |
| **Constraints** | Limited programming knowledge; no software installations; needs a visual interface; reviews projects across devices. |

| Name, Role | Charles — Project Manager |
|---|---|
| **Context** | Coordinates developers and designers. Monitors development through GitHub and explains project progress to stakeholders without writing code. |
| **Goals** | Simplify progress updates; identify when features appeared; visualize development stages; align the team and stakeholders. |
| **Pain Points** | Technical commit messages; time-consuming investigations; inconsistent commit logs; lack of visual product history. |
| **Constraints** | Limited analysis time; avoids source code; needs an accurate visual timeline; requires a browser-based tool. |


## Test Plan

Git Gallery will use two categories of tests to verify the user stories and acceptance criteria in [the Sprint 0 artifact](docs/sprint0-artifacts/Sprint0.md). These tests are planned for implementation as the application is developed.

### 1. Unit Testing

Unit tests will check individual functions in isolation, using mocked GitHub and AI responses so results are repeatable and do not depend on external services.

- **Repository validation:** Check valid GitHub repository URLs, empty or malformed inputs, unsupported dependencies, and missing HTML pages. Test commit-count boundaries of 0, 1, 50, and 51 to verify the supported 1–50 commit limit.
- **Commit selection and grouping:** Verify that selected commits belong to the repository and that AI-generated groups contain consecutive commits, with each analyzed commit appearing exactly once.
- **Processing status:** Verify that capture results produce the correct Complete, Partially Complete, or Failed status, while preserving successful results and recording failure reasons.
- **Screenshot processing:** Verify that screenshots are associated with the correct commit and selected HTML page. Test successful captures, missing screenshots, individual capture failures, and multiple screenshots across different commits.
- **Visual comparison:** Verify that when two commits are selected for comparison, the correct screenshots are matched to those commits and ordered correctly according to the comparison rules.
- **Error-message generation:** Verify that specific failures produce the correct user-facing error message.
- **AI response validation:** Verify that AI responses follow the expected structure, reference only valid commits and screenshots, and handle missing, malformed, or incomplete responses correctly.
  

Unit tests will run during development and before merging changes. Each test will compare the actual result with a defined expected result. AI response tests use local mocked responses and must not call a live AI API.

### 2. Integration and End-to-End Testing

These tests will verify that repository retrieval, screenshot capture, saved results, AI services, and the user interface work together. Small public test repositories with known HTML, CSS, and JavaScript changes will provide predictable inputs.

- **Complete user workflow:** Submit a supported repository, select an HTML page and commits, generate screenshots, navigate the visual timeline, compare versions, and reopen the saved analysis from the project gallery. Confirm that each screenshot matches its selected commit.
- **Failure handling and recovery:** Test inaccessible repositories, unsupported projects, GitHub or AI service failures, and individual screenshot failures. Confirm that users receive clear messages, successful captures remain available, and earlier saved analyses are preserved. Leave and reopen an analysis during processing to verify that progress is retained.
- **AI output quality:** Compare screenshots with known visible changes and an unchanged screenshot pair. Verify that explanations describe observable differences without inventing changes or unsupported behavior, and that commit-group recommendations refer to real commits and supporting changes. Use controlled responses for repeatable automated checks and manually review live AI results for accuracy.
- **Saved analysis and gallery:** Verify that completed analyses can be saved, reopened, renamed, and deleted. Confirm that repository information, commits, screenshots, AI results, and processing status are restored correctly when an analysis is reopened.
- **Screenshot pipeline:** Verify that selected commits are processed correctly and that screenshots are generated for the correct version of the project. Confirm that each screenshot is matched with the correct commit and selected HTML page.
  

Integration and end-to-end tests will run after major feature integration and before each sprint demonstration. Results will be checked against the relevant acceptance criteria, and failed scenarios will be recorded and retested after fixes.

## Context Diagram

Git Gallery is shown as one system in the context diagram. A user (project manager or web designer) provides repositories, commit selections and receives the gallery, progress info, timelines, screenshots, and comparisons. GitHub provides repository files and commits histories. The AI service receives commit-change info or screenshot pairs and returns grouping recommendations or visual analysis. Internal parts of Git Gallery have not been represented here, like database, processing, storage, etc.

![Context diagram](docs/sprint1-artifacts/sprint1-context-diagram.png)

## AI Use Statement

We used multiple AI tools to support brainstorming, prototype examples, create documentation, and review the project for submission. 

| Tool | How it was used |
|---|---|
|Figma Make| Brainstormed interface designs and UX elements. Examined how they were built and referenced them when constructing our prototype. Used to learn how to build our prototype and how Figma works. |
|ChatGPT| Helped us understand how our project could be broken down into different testing categories based on our user scenarios and project requirements. |
|Codex| Helped explain architectures and their tradeoffs. Converted text and tables into markdown equivalences. Reviewed Readme against sprint1 rubric. |

### Reviews and Edits

We mainly used AI to brainstorm and learn while building up sprint 1. AI would constantly deviate or produce results not aligned with our end goal, so we would pull out the core ideas that we liked and put them into our own words that match our requirements. 

#### Examples:

- During architecture brainstorming the project scope would creep to include things like redis in-memory DBs, or multiple microservices. Instead we pulled out only the things necessary to produce a working prototype. 

- Creating the figma prototype, figma make would be prompted to create UX flows or create UI elements. These elements and UX setups would then be examined to learn how they work and how we could make our own. 

#### Models

Figma Make: auto
ChatGPT: GPT-6.1 Sol
Codex: GPT-6 Astra

## Installation and local setup

### MongoDB

From the repository root:

```sh
docker compose up
```

This starts the docker container in your running terminal. The container will stop if you close the terminal. 

The backend is configured to use:

- **Connection:** `mongodb://localhost:27017/`
- **Database:** `git_gallery`

MongoDB stores its data in the Docker volume named `mongo_data` in `compose.yaml`, so the data persists when the container is stopped and restarted.

### Backend

From the repository root:

```sh
cd backend
```

Create a Python virtual environment inside the backend folder. This keeps the project's Python dependencies separate from other projects.

**macOS / Linux:**

```sh
python3 -m venv .venv
source .venv/bin/activate
```

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Your terminal prompt will usually show `(.venv)` once the environment is active.

Install the backend dependencies:

```sh
python -m pip install -r requirements.txt
```

Check the Django configuration and apply the project gallery database migration:

```sh
python manage.py check
python manage.py migrate
```

Start the backend:

```sh
python manage.py runserver
```

Leave this terminal running. The backend should be available at:

http://127.0.0.1:8000

### Frontend

```sh
cd frontend
npm install
npm run dev
```

### Shared project and analysis API

The project gallery is shared by everyone using the same MongoDB-backed installation and does not require sign-in:

- `GET /api/projects/` lists shared projects and their current status.
- `GET /api/projects/<project-id>/` returns a project's details and latest analysis.
- `POST /api/analyses/` starts a new analysis.

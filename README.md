# Jemir Ambojia Portfolio

**Live website:** [View my portfolio](https://jemzzz13.github.io/Student_Portfolio/)

## About
I am a BSIT (Bachelor of Science in Information Technology) student at FEU Cavite, 2024–2027, interested in web design, UI/UX basics, database design and software development.
My portfolio presents my work in web systems, mobile app design and desktop applications, and my project contributions.

## Technologies Used
- HTML5 — page structure and accessible markup
- CSS3 — responsive layout (Grid/Flexbox), design tokens, mobile slide-in menu
- JavaScript — mobile navigation menu, active-section highlight, contact form validation
- Python/Flask — local web server for the portfolio
- Figma / Canva — layout and visual design of the site
- Visual Studio Code — code editor
- Git & GitHub — version control
- GitHub Pages — static hosting for the public site (admin editing requires Flask)

## Featured Projects
| Project | Purpose | Tools | My contribution |
|---|---|---|---|
| Campus Event Finder | Proposed mobile app to discover school events | Figma, Canva | App screens and user flow design |
| Munting Ilog Barangay Portal | Academic web system for requesting certificates and tracking status | HTML, CSS, SQL | Interface and request database design |
| Study Buddy Planner | Personal desktop planner for deadlines and study sessions | Python or Java, SQL | Individual project: planning, coding, testing |

## Screenshot
![Preview of my portfolio homepage](assets/portfolio-preview.png)

## Run Locally
1. Install Python 3.10 or newer.
2. From the portfolio folder, create a virtual environment and install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Start the Python web app:
   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```
4. Visit `http://127.0.0.1:5000`. Use the Flask address for admin login and registration (not VS Code Live Server or a `file://` URL); the templates require Flask to render their security tokens and account state. Open `/access` for the Login and View Only choices. On first use, register at `/registration.html`; registration is restricted to this computer. After setup, sign in at `/login` and edit personal details, upload a profile photo, manage project cards, and upload certificate images at `/admin`.

### GitHub Pages deployment
GitHub Pages only hosts static files; it cannot run the Flask admin or session API. Publish the entire website folder from the repository root, including the `css/`, `js/`, and `assets/` folders alongside `index.html` and `content.json`. Preserve folder and file-name capitalization. If any of those folders are missing from the deployed branch, the page will appear unstyled or its dynamic project content and images will not load. The public page falls back to `content.json`; use a Flask host to enable admin login and editing.

### Admin setup
The first-run setup page saves the username and password hash outside the project folder. Use a unique password (12 or more characters recommended). Image uploads accept PNG, JPEG, and WebP files up to 5 MB and are stored in `assets/uploads/`. To keep login sessions valid across server restarts, optionally set a persistent Flask signing key before starting the server:
```powershell
$env:FLASK_SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
.\.venv\Scripts\python.exe app.py
```
To manually reset the password, set `ADMIN_PASSWORD` in the server environment and restart Flask; that environment password overrides the saved hash. Credentials are stored under `%USERPROFILE%\.jemir-portfolio` by default; set `PORTFOLIO_DATA_DIR` to change that location. Keep this folder persistent and private. For an HTTPS deployment, also set `$env:ADMIN_COOKIE_SECURE = "1"`. The server needs write access to the data folder, `content.json`, and `assets/uploads/`. GitHub Pages is static hosting and cannot run this admin backend; use a Python/Flask host with persistent writable storage if you deploy the admin.

## Folder Structure
- `index.html` — main page (Home, About, Skills, Projects, Contact)
- `admin.html` — authenticated admin editor template rendered at `/admin`
- `loginpage.html` and `css/loginpage.css` — styled admin login page rendered at `/login`
- `registration.html` and `css/registration.css` — local-only first-admin registration page at `/register`
- `access/index.html` — Login and View Only choices
- `app.py` — Flask web server
- `content.json` — shared profile, project, and achievement content
- `requirements.txt` — Python dependencies
- `css/style.css` — all styles and responsive rules
- `css/admin.css` — admin editor styles
- `css/access.css` and `css/style.css` — entry page and shared portfolio styles
- `js/main.js` — public page rendering, mobile menu, nav highlighting, contact form
- `js/admin.js` — authenticated admin editor
- `templates/login/setup.html` — local first-run admin setup
- `demos/` — separate interactive `index.html` sample sites for each project
- `assets/` — profile, favicon, preview image, and project mockups
- `assets/projects/` — project-specific SVG mockups
- `docs/` — design layout and project documentation

## Credits
- Layout and design system — my own Canva design, "Personal Portfolio Website Design"
- Fonts — [Space Grotesk](https://fonts.google.com/specimen/Space+Grotesk) and [DM Sans](https://fonts.google.com/specimen/DM+Sans) via Google Fonts (SIL Open Font License)
- Project mockup images — drawn by me as SVG for this site
- Team project credit — [add teammates and my specific role, if applicable]

## Contact
- [GitHub profile](https://github.com/YOUR-USERNAME)
- [LinkedIn profile](https://www.linkedin.com/in/YOUR-LINKEDIN)
- Email: [jemambojia15@gmail.com](mailto:jemambojia15@gmail.com)

import csv
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

from flask import Flask, request, render_template_string

app = Flask(__name__)

# ---------------------------------------------------------------------------
# Settings you can change without touching the quiz logic.
# Set these as environment variables on whatever hosts this app.
# ---------------------------------------------------------------------------

# Where captured emails are sent. Any service that accepts a webhook works
# (Make, Zapier, a Wix automation, your email provider). Receives JSON:
# {"email", "first_name", "result", "score", "submitted_at"}
LEAD_WEBHOOK_URL = os.environ.get("LEAD_WEBHOOK_URL", "")

# Optional backup: also append each lead to this CSV file.
# Note: many hosts wipe local files on restart, so do not rely on this alone.
LEADS_CSV = os.environ.get("LEADS_CSV", "")

# The email box only appears (and is only required) once a place to save
# emails is set up. Until then the quiz works like before, so no one is asked
# for an email that would be thrown away.
CAPTURE_ENABLED = bool(LEAD_WEBHOOK_URL or LEADS_CSV)

# Where the buttons on the results page send people.
SITE_URL = os.environ.get("SITE_URL", "https://www.meannadk.com").rstrip("/")
PROGRAM_URL = os.environ.get(
    "PROGRAM_URL",
    SITE_URL + "/challenge-page/6ce4628d-69fe-4024-a478-b5144e31083c",
)
BOOKING_URL = os.environ.get("BOOKING_URL", SITE_URL + "/booking-calendar/clarity-session")

# ---------------------------------------------------------------------------
# Quiz content
# ---------------------------------------------------------------------------

QUESTIONS = [
    ("How often do you feel overwhelmed or stuck?",
     ["Almost always", "Often", "Sometimes", "Rarely"]),
    ("How consistent are you with practicing mindfulness or self-care?",
     ["Not consistent at all", "Rarely", "Occasionally", "Very consistent"]),
    ("How important is it to you to make a lifestyle change?",
     ["Not important", "Somewhat important", "Very important", "Extremely important"]),
    ("How prepared do you feel to take actionable steps toward your goals?",
     ["Never", "Slightly prepared", "Moderately prepared", "Fully prepared"]),
    ("How often do you celebrate your wins, big or small?",
     ["Never", "Rarely", "Occasionally", "Regularly"]),
    ("How connected do you feel to your core values?",
     ["Not connected", "Slightly connected", "Moderately connected", "Deeply connected"]),
    ("How often do you take time to pause and reflect on your progress?",
     ["Never", "Rarely", "Occasionally", "Regularly"]),
    ("How often do you practice gratitude intentionally?",
     ["Never", "Rarely", "Sometimes", "Often"]),
    ("How often do you prioritize physical movement in your day?",
     ["Never", "Rarely", "Occasionally", "Often"]),
    ("How often do you set aside time for personal reflection?",
     ["Never", "Rarely", "Occasionally", "Often"]),
]
LETTERS = "ABCD"

# Scores run from 10 (all first answers) to 40 (all last answers).
# Bands split that range into three even groups.
RESULTS = [
    # (highest score in band, label, message, pdf link, recommended (name, link))
    (20, "STARTING LINE",
     "You are at the STARTING LINE. Small steps will make a big difference.",
     "https://9c428778-7ec4-4d4f-b578-316e46ca64cb.usrfiles.com/ugd/9c4287_0cdeb9323eca4413a4068ba95ca53031.pdf",
     ("Start Here Journal", SITE_URL + "/product-page/start-here-journal")),
    (30, "BUILDING MOMENTUM",
     "You are BUILDING MOMENTUM. Consistency is key to lasting change.",
     "https://9c428778-7ec4-4d4f-b578-316e46ca64cb.usrfiles.com/ugd/9c4287_0b5509e208034a57be546d14bdc43e93.pdf",
     ("Mindful Moments: 30 Days of Meditations and Journaling",
      SITE_URL + "/product-page/mindful-moments-30-days-of-meditations-and-journaling-to-quiet-the-noise")),
    (40, "THRIVING IN PLACE",
     "You are THRIVING IN PLACE. Keep nurturing your journey to deeper peace.",
     "https://9c428778-7ec4-4d4f-b578-316e46ca64cb.usrfiles.com/ugd/9c4287_656b6736b6474552ac3e2b079cae732a.pdf",
     ("a Clarity Session", BOOKING_URL)),
]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# ---------------------------------------------------------------------------
# Page template
# ---------------------------------------------------------------------------

quiz_template = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Mindfulness Snapshot Quiz | MeannaDK</title>
  <meta name="description" content="Answer 10 quick questions to see where you are on your mindfulness journey and get your free personalized tracker.">
  <style>
    :root {
      --ink: #2b2a33;
      --muted: #5f5d6b;
      --bg: #faf7f3;
      --card: #ffffff;
      --accent: #5b3f8c;
      --accent-dark: #432c6b;
      --line: #e3dde8;
      --error: #a32020;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Georgia, "Times New Roman", serif;
      color: var(--ink);
      background: var(--bg);
      line-height: 1.55;
    }
    .wrap { max-width: 640px; margin: 0 auto; padding: 24px 16px 48px; }
    h1 { font-size: 1.8rem; line-height: 1.2; margin: 0 0 8px; }
    h2 { font-size: 1.4rem; margin: 0 0 8px; }
    .lead { color: var(--muted); margin: 0 0 24px; }
    .card {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 18px;
      margin: 0 0 16px;
    }
    fieldset { border: 0; margin: 0; padding: 0; }
    legend { font-weight: bold; padding: 0; margin-bottom: 10px; }
    .option {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 10px 12px;
      border: 1px solid var(--line);
      border-radius: 8px;
      margin-bottom: 8px;
      cursor: pointer;
    }
    .option:hover { border-color: var(--accent); }
    .option input { width: 20px; height: 20px; accent-color: var(--accent); flex: none; }
    .field { margin-bottom: 14px; }
    .field label { display: block; font-weight: bold; margin-bottom: 4px; }
    .field input[type=text], .field input[type=email] {
      width: 100%;
      font: inherit;
      padding: 12px;
      border: 1px solid var(--muted);
      border-radius: 8px;
    }
    .btn {
      display: inline-block;
      font: inherit;
      font-weight: bold;
      color: #fff;
      background: var(--accent);
      border: 0;
      border-radius: 8px;
      padding: 14px 22px;
      text-decoration: none;
      cursor: pointer;
    }
    .btn:hover { background: var(--accent-dark); }
    .btn.secondary { background: #fff; color: var(--accent); border: 2px solid var(--accent); }
    .btn.secondary:hover { background: var(--bg); }
    a:focus-visible, button:focus-visible, input:focus-visible {
      outline: 3px solid #1a73e8;
      outline-offset: 2px;
    }
    .small { font-size: 0.85rem; color: var(--muted); }
    .error {
      background: #fdeeee;
      border: 1px solid var(--error);
      color: var(--error);
      border-radius: 8px;
      padding: 12px;
      margin-bottom: 16px;
    }
    .actions { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 16px; }
    .hp { position: absolute; left: -9999px; height: 0; overflow: hidden; }
    @media (max-width: 480px) {
      h1 { font-size: 1.5rem; }
      .btn { width: 100%; text-align: center; }
    }
  </style>
</head>
<body>
<main class="wrap">

{% if result %}
  <h1>Your Results Are In...</h1>
  <div class="card" aria-live="polite">
    <h2>{{ label }}</h2>
    <p>{{ result }}</p>
    <p>
      <a class="btn" href="{{ pdf_link }}" download>Download your tracker</a>
    </p>
  </div>

  <div class="card">
    <h2>Your next step</h2>
    <p>Based on your result, here is where we suggest you start.</p>
    <div class="actions">
      <a class="btn" href="{{ rec_url }}" target="_top">Get {{ rec_name }}</a>
    </div>
  </div>

  <div class="card">
    <p><strong>Want to take your mindfulness further? Check out our 'Mindfulness in 5' program and discover how just 5 minutes can help you achieve calm and balance.</strong></p>
    <div class="actions">
      <a class="btn secondary" href="{{ program_url }}" target="_top">Explore Mindfulness in 5</a>
      <a class="btn secondary" href="{{ booking_url }}" target="_top">Book a Clarity Session</a>
    </div>
  </div>

{% else %}
  <h1>Welcome to Your Mindfulness Snapshot Quiz!</h1>
  <p class="lead">Ten quick questions. Answer honestly, there are no wrong answers. You will get your result and a free tracker to download.</p>

  {% if errors %}
  <div class="error" role="alert">
    <strong>Almost there.</strong>
    <ul>
      {% for e in errors %}<li>{{ e }}</li>{% endfor %}
    </ul>
  </div>
  {% endif %}

  <form method="POST" novalidate>
    {% for q in questions %}
    {% set n = loop.index %}
    <div class="card">
      <fieldset>
        <legend>{{ n }}. {{ q[0] }}</legend>
        {% for opt in q[1] %}
        <label class="option">
          <input type="radio" name="q{{ n }}" value="{{ loop.index }}" required
                 {% if answers.get('q' ~ n) == (loop.index|string) %}checked{% endif %}>
          <span>{{ letters[loop.index0] }}) {{ opt }}</span>
        </label>
        {% endfor %}
      </fieldset>
    </div>
    {% endfor %}

    <div class="card">
      {% if capture %}
      <h2>Where should we send your results?</h2>
      <div class="field">
        <label for="first_name">First name</label>
        <input type="text" id="first_name" name="first_name" autocomplete="given-name" value="{{ first_name }}">
      </div>
      <div class="field">
        <label for="email">Email address</label>
        <input type="email" id="email" name="email" autocomplete="email" required value="{{ email }}">
      </div>
      {% endif %}
      <div class="hp" aria-hidden="true">
        <label for="website">Leave this field empty</label>
        <input type="text" id="website" name="website" tabindex="-1" autocomplete="off">
      </div>
      {% if capture %}<p class="small">By submitting, you agree to receive your results and occasional emails from MeannaDK. Unsubscribe any time.</p>{% endif %}
      <button class="btn" type="submit">See my results</button>
    </div>
  </form>
{% endif %}

</main>
</body>
</html>
"""

# ---------------------------------------------------------------------------
# Lead capture
# ---------------------------------------------------------------------------

def save_lead(email, first_name, label, score):
    """Send the lead to the webhook and/or CSV. Never blocks the quiz result."""
    lead = {
        "email": email,
        "first_name": first_name,
        "result": label,
        "score": score,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }

    if LEAD_WEBHOOK_URL:
        try:
            req = urllib.request.Request(
                LEAD_WEBHOOK_URL,
                data=json.dumps(lead).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=5)
        except Exception as exc:
            app.logger.error("Lead webhook failed: %s", exc)

    if LEADS_CSV:
        try:
            is_new = not os.path.exists(LEADS_CSV)
            with open(LEADS_CSV, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(lead.keys()))
                if is_new:
                    writer.writeheader()
                writer.writerow(lead)
        except Exception as exc:
            app.logger.error("Lead CSV write failed: %s", exc)

    if not LEAD_WEBHOOK_URL and not LEADS_CSV:
        app.logger.warning(
            "A lead was submitted but neither LEAD_WEBHOOK_URL nor LEADS_CSV "
            "is set, so the email was NOT saved anywhere."
        )


def band_for(score):
    for top, label, message, pdf, rec in RESULTS:
        if score <= top:
            return label, message, pdf, rec
    return RESULTS[-1][1:]


def render(**kwargs):
    context = dict(
        questions=QUESTIONS,
        letters=LETTERS,
        result=None,
        errors=[],
        answers={},
        first_name="",
        email="",
        capture=CAPTURE_ENABLED,
        program_url=PROGRAM_URL,
        booking_url=BOOKING_URL,
        rec_name="",
        rec_url=SITE_URL,
    )
    context.update(kwargs)
    return render_template_string(quiz_template, **context)


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method != "POST":
        return render()

    answers = {f"q{i}": request.form.get(f"q{i}", "") for i in range(1, len(QUESTIONS) + 1)}
    first_name = request.form.get("first_name", "").strip()[:60]
    email = request.form.get("email", "").strip()[:254]

    # Bots fill hidden fields. Show a normal-looking page and save nothing.
    if request.form.get("website"):
        return render(result="Thank you!", label="", pdf_link="#")

    errors = []
    missing = [i for i in range(1, len(QUESTIONS) + 1)
               if answers[f"q{i}"] not in ("1", "2", "3", "4")]
    if missing:
        nums = ", ".join(str(i) for i in missing)
        errors.append(f"Please answer question{'s' if len(missing) > 1 else ''} {nums}.")
    if CAPTURE_ENABLED and not EMAIL_RE.match(email):
        errors.append("Please enter a valid email address so we know where to send your results.")

    if errors:
        return render(errors=errors, answers=answers, first_name=first_name, email=email)

    score = sum(int(v) for v in answers.values())
    label, message, pdf_link, (rec_name, rec_url) = band_for(score)
    if CAPTURE_ENABLED:
        save_lead(email, first_name, label, score)

    return render(result=message, label=label, pdf_link=pdf_link,
                  rec_name=rec_name, rec_url=rec_url)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)

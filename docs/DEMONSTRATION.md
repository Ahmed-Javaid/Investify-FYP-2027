# Investify: FYP-1 final live demonstration (slide 14)

The committee's format is an uninterrupted talk of 5–7 minutes, then a live
demonstration, then questions. The talk (slides 1–13) takes 390 seconds. The
live demonstration on slide 14 follows it and takes 210 seconds in three parts
of 70 seconds: Rafay Ul Haq, then Soban Ahmad, then Ahmed Javaid.

The demonstration goes beyond the happy path three times: a tampered
explanation is rejected by the checker, a wrong password gets status 401, and a
confidence below the profile's required level shows Observe. Setup commands are
in the [team guide](TEAM_GUIDE.md#demo-setup). If the live demonstration fails,
play the backup video described in the
[team guide](TEAM_GUIDE.md#demo-video-backup).

## Before the demonstration

1. The recorded viewer runs at **http://127.0.0.1:8507** and shows
   **Overview**. Keep its server terminal open, out of sight.
2. An editor shows `.github/workflows/mideval-evidence.yml` at the
   `leakage-canary` job. A second tab holds
   `evidence/panel_gate_b_20261115_run01.json`, the backup for the research
   findings.
3. A terminal shows the finished canary run from the team guide: three passed
   tests.
4. A private browser window is ready for the research service, signed out: the
   deployed address, **https://investify-mim7.onrender.com**, or the local
   service at **http://127.0.0.1:8000/**. After any rehearsal, close every
   private window, which clears the session cookie, and open a new one.
   Render's free instance sleeps after 15 minutes without requests, and the
   next request wakes it in about a minute, so open its `/health` just before
   the talk begins. The member who created the demonstration account types its
   password; no password appears on screen or in any file.
5. The backup video is open in a player, paused at the start.

## 1. Rafay Ul Haq, 70 seconds: the decision, its evidence and the risk profile

1. On **Overview**, click **Open the decision walkthrough**. The case bar
   reads **NVDA · 21 Dec 2023 · 5-session horizon · Alpaca, multiclass
   calibration (frozen)**, with the policy chip **Observe**. If it shows another
   case, choose this one under **Change the recorded case**. On **Onboarding**,
   say that Investify is educational, that losses are possible and that no
   trades are executed, then click **Next**.
2. On **Decision**, point at the policy outcome, **No recommendation
   (Observe)**, and at the confidence gauge: the calibrated probability of the
   recorded class is **33.3%** (33.34% in the record), far below the
   confidence that a profile requires.
3. Point at the candlestick chart: NVDA's daily bars and volume for the 60
   sessions up to 21 December 2023. The decision day is shaded; the amber band
   marks the five sessions that the label looks ahead to, and no price is shown
   there. The 20-day Bollinger band and the 200-day average are switches on the
   Evidence step.

   Say: **"This is NVDA's recorded decision for 21 December 2023, looking five
   trading sessions ahead. The chart is historical context, not a forecast, and
   the gauge shows why the headline is Observe: the model is barely more sure
   than a guess among three classes."**
4. In **Not sure what to decide?**, pick one question, for example **Why is it
   Observe?**, and point at the first line of the answer. Say that every answer
   is built by fixed rules from this record, with its exact numbers; the
   language-model version that answers free questions comes in Iteration 3.
5. Click **Next** to open **Evidence**. Under **Technical analysis**, choose
   **MACD histogram**: value **0.0963**, contribution **+0.1874**. Switch to
   **News sentiment** and choose **Average headline sentiment**: **−0.1419**,
   contribution **+0.0759**.

   Say: **"FinBERT scores the tone of each headline; SHAP shows how this model
   used the input. Slightly negative tone with a positive contribution is not a
   contradiction: one describes the text, the other the model's response."**
6. Click **Next** to open **Risk profile**. Expand the form and point at
   question 2: **"On a TV game show, you can pick one of these options. Which do
   you take?"** At Mid-1 this item read "Game-show choice?". Collapse the form,
   click **Cautious example**, then **Higher-tolerance example**: **R = 0,
   required confidence 80%** and **R = 1, required confidence 50%**.

   Say: **"Both profiles need more confidence than the record's 33.34%, so both
   show Observe. The profile decides whether a direction may be shown; it never
   changes the model's probabilities."** This is the first case beyond the
   happy path.

## 2. Soban Ahmad, 70 seconds: a tampered explanation and the research findings

1. Click **Next** to open **Explanation check**, then **Check explanation**:
   the unchanged candidate is accepted.
2. Click **Inject wrong probability**, then **Check explanation**. Show
   **Candidate rejected** and **Verified fallback emitted**. The candidate
   claims **1.00%**; the separately checked replacement restores **33.34%** and
   keeps **Policy outcome: Observe**. This is the second case beyond the happy
   path.

   Say: **"The checker compares every number, direction and feature name in
   the text with the record. A wrong number is rejected, and the replacement is
   checked on its own before it is shown."**
3. Click **Restore record facts**, then **Check explanation**, leaving a clean
   accepted result.
4. Open **Research findings** (on Overview, **See the research findings**).
   Choose **Gate B**: not passed. Point at the four conditions: B1 met
   (+0.0269 over the linear rule), B2 not met (−0.0156 against chance), B3 not
   met (−0.0342 on calibration), B4 met (permuted labels at chance, canary
   caught). Choose **C3 divergence**: no measurable value, with NSD minus N at
   −0.0055 and its interval from −0.0136 to +0.0024.

   Say: **"Both rules were committed before their results. XGBoost beats the
   linear rule only because that rule is below chance, so Gate B is not passed,
   and adding Reddit divergence did not help. Both null results are reported as
   they came out."**

   If the findings view does not load, show the receipt tab instead:
   `"gate_b_status": "not_passed"` and the four `conditions`,
   `B1_beats_linear` true, `B2_beats_chance` false, `B3_better_calibrated`
   false and `B4_controls` true.

## 3. Ahmed Javaid, 70 seconds: the canary in CI and the service sign-in

1. In the editor, show the `leakage-canary` job: it runs on `ubuntu-latest` and
   `windows-latest`, its step is **Fail the build if the leakage canary stops
   firing**, and the `delivery` job lists it under `needs`, so nothing is
   delivered while the canary is quiet.
2. Switch to the canary terminal and point at
   `test_canary_fires_and_the_clean_arm_does_not PASSED` and
   `test_the_check_fails_when_the_leak_is_removed PASSED`.

   Say: **"The job runs the real harness code on a seeded random-walk market.
   The centred arm must read LEAK, at +0.2439, and the clean arm PASS, at
   +0.0137. The mutation test replaces the centred feature by the trailing one
   and shows that the check then fails, so a quiet detector breaks the
   build."**
3. Switch to the private window and open the service address. The service
   sends the browser to its sign-in page, **Sign in to the research service**,
   a page without any script. Type the demonstration username with a wrong
   password and click **Sign in**: the page answers **That username and
   password do not match.** with status 401, and nothing else opens. This is
   the third case beyond the happy path.
4. Open `/health`: it answers without a sign-in, with `"ready": true`, the
   number of recorded sessions and the source hashes. Go back to the sign-in
   page and sign in with the right password (typed by the member who created
   the account): the Investify home page loads, and its explanation
   certificate shows **57/57** claims verified for NVDA on 21 December 2023;
   the showcase is below it.

   Say: **"Browsers sign in on this page, scripts with a password or a key, and
   nothing but /health and this page opens without one. Passwords are stored
   only as salted hashes, ten failed sign-ins in a minute lock the client out
   with status 429, and no response contains a price, volume, headline, post or
   tweet."**

## Beyond the happy path

| Case | What to do | What the panel sees |
| --- | --- | --- |
| Tampered explanation | Explanation check: **Inject wrong probability**, then **Check explanation** | **Candidate rejected**; the checked fallback restores 33.34% and still says Observe |
| Wrong password | Sign-in page: the demonstration username with a wrong password | Status 401 and **That username and password do not match.**; nothing else is reachable |
| Confidence below the threshold | Risk profile: **Cautious example**, then **Higher-tolerance example** | Required confidence 80% and 50% against 33.34%: Observe for both |
| Defect D7, if the panel asks | Explanation check: replace the confidence in the editable candidate with a percentage of several hundred digits, then **Check explanation** | Rejected as an invalid claim, with the checked fallback; fixed in Iteration 2, commit `239fade` |

Show one wrong password only. Ten failed sign-ins in a minute lock the client
out with status 429, which would block the correct sign-in for the rest of
that minute.

## If asked what runs live

**Profile scoring, the confidence gate, the decision helper's answers, the
explanation checks, rejection and fallback, and the service's sign-in run
live.** Model fitting, headline scoring, predictions, the Gate B and C3 runs
and the canary run shown in the terminal were recorded before the talk;
opening the demonstration does not call a language model or fetch current
prices. The canary test can be run again on request with the command in the
team guide.

## What the case choices mean

All six recorded cases contain **the same 186 NVDA evaluation dates**, not six
stocks. Alpaca supplies market and news data; FNSPID is an alternative
historical news corpus. The six companies added in Iteration 2 are in the
Gate B and C3 studies, shown under **Research findings**, not in the
walkthrough.

| Choice | Why it exists |
| --- | --- |
| **Alpaca, multiclass calibration (frozen)** | Main demonstration: temperature calibration keeps the raw classes and exposes low confidence. "Frozen" means the fitted classifier and scaler stayed fixed through calibration and evaluation. |
| **Alpaca, multiclass calibration (refit)** | Comparison: the classifier trained again offline on a later training block, with the earlier calibration transferred. Selecting it does not retrain. |
| **Fresh Alpaca, frozen classifier** | October rerun keeping the original calibration failure: every output became Buy. |
| **Fresh Alpaca, refit classifier** | The original refit comparison, with the same all-Buy failure. |
| **Archived Alpaca** | September Alpaca baseline, kept for comparison. |
| **Archived FNSPID** | Original corpus baseline; its timestamp precision and ticker coverage motivated the source change. |

Stay on the first case during the demonstration. The four older cases are
ineligible for directional suggestions.

## If something fails

- **The viewer does not answer:** restart it with the team guide's command, or
  run `powershell -File tools\start_guided_demo.ps1` on the project laptop.
- **The deployed address does not load within a minute:** switch to the local
  service at http://127.0.0.1:8000/ prepared before the talk.
- **The canary terminal was closed:** show the job in the workflow file and
  re-run the test with the team guide's command after the questions, if the
  panel asks.
- **Nothing on the laptop works:** play the backup video and narrate it in the
  same three parts.

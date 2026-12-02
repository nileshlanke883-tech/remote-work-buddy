# Remote Work Buddy

Slack मधून focus session सुरू/बंद करा, ब्रेकची आठवण मिळवा आणि आजचा tracked work time पाहा. हा Python app Slack Socket Mode वापरतो, त्यामुळे public server किंवा Request URL चालवण्याची गरज नाही. Session data स्थानिक SQLite database मध्ये साठतो.

## 1. काय लागेल

- Python 3.10 किंवा नंतरची आवृत्ती
- Slack workspace मध्ये app तयार/install करण्याची परवानगी
- App चालू ठेवण्यासाठी तुमचा संगणक (संगणक बंद असेल तर reminders थांबतील)

## 2. Slack app तयार करा

1. [Slack API Apps](https://api.slack.com/apps) उघडा आणि **Create New App → From an app manifest** निवडा.
2. तुमचा workspace निवडा. `slack-manifest.json` मधील JSON manifest paste करून app तयार करा.
3. **OAuth & Permissions → Install to Workspace** दाबा. `xoxb-...` bot token copy करा.
4. **Basic Information → App-Level Tokens → Generate Token and Scopes**. Token ला `connections:write` scope देऊन `xapp-...` token copy करा.
5. Install नंतर Slack मध्ये `/buddy` टाइप करून command दिसतो का ते तपासा.

## 3. Python environment सेट करा

```powershell
cd path\to\remote-work-buddy
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env` उघडून `SLACK_BOT_TOKEN` आणि `SLACK_APP_TOKEN` मध्ये tokens भरा. वेळा बदलण्यासाठी `DEFAULT_WORK_MINUTES`, `DEFAULT_BREAK_MINUTES` बदला. भारतासाठी `TIMEZONE=Asia/Kolkata` योग्य आहे.

## 4. Bot चालवा

```powershell
python app.py
```

पहिल्या run नंतर `remote_work_buddy.db` तयार होईल. Terminal चालू ठेवा. Slack मध्ये हे commands वापरा:

| Command | कृती |
|---|---|
| `/buddy start` | default वेळेसह focus सुरू |
| `/buddy start 45 10` | 45 मिनिटे काम, नंतर 10 मिनिटे ब्रेक |
| `/buddy status` | चालू session व पुढील ब्रेक |
| `/buddy stop` | session थांबवा |
| `/buddy report` | आजचा tracked वेळ, sessions व reminders |

## 5. Productivity मोजमाप

`/buddy report` आजचे tracked session durations बेरीज करतो. Session stop न केल्यास report मध्ये start पासून report time पर्यंतचा कालावधी येतो. Break count म्हणजे bot ने पाठवलेल्या reminders ची संख्या; प्रत्यक्ष ब्रेक घेतल्याची खात्री नाही.

## कसे काम करते

- Slash command handler SQLite मध्ये session तयार/बंद करतो.
- Background reminder loop दर काही सेकंदांनी पुढील break due आहे का ते पाहतो.
- Due झाल्यावर त्याच Slack channel मध्ये user ला reminder देतो आणि पुढील reminder break संपल्यानंतर ठेवतो.
- `DATABASE_PATH` ने database location बदलता येते. `.env` आणि database commit करू नका.

## अडचण आल्यास

- Command दिसत नाही: app workspace मध्ये install आहे का आणि `/buddy` command manifest मध्ये आहे का तपासा.
- `not_authed`: `.env` मधील `xoxb-...` bot token तपासा.
- Socket Mode जोडत नाही: app-level `xapp-...` token ला `connections:write` scope आहे का तपासा.
- Channel मध्ये bot ला invite करा: `/invite @Work Buddy`.

## मर्यादा

हा personal/local prototype आहे. Bot process बंद असताना reminders पाठवले जात नाहीत. Production वापरासाठी hosted worker, data retention controls, per-user timezone settings आणि error monitoring जोडा.

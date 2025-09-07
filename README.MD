# VJudge Telegram Bot

A Telegram bot for **tracking VJudge contests** with live updates, host management, and admin approval system.  

---

## Features

- Multi-host contest tracking (any approved user can host contests).  
- Keyword-based contest filtering (contest title contains host-defined keyword).  
- Live alerts:
  - First problem solved by any user.  
  - Leader (#1) change alerts.  
- Daily top rank summary for the active contest.  
- Admins can approve hosts, change keywords, or remove hosts.  
- Supports multiple Telegram groups independently.  

---

## Bot Commands

### Core Commands
| Command | Description |
|---------|-------------|
| `/start` | Start the bot. Will prompt admins to add a host if none exist. |
| `/stop` | Stop contest updates. |
| `/contests` | Show currently running contests for all approved hosts. |
| `/ActivateContestUpdate` | Select the contest to track if multiple contests are running. |
| `/rank` | Show current top 5 ranking of the active contest. |
| `/TopRanked` | Show the current leader (Rank #1). |
| `/FinalRank` | Show final standings (if contest ended). |

### Host Management (Admin Only)
| Command | Description |
|---------|-------------|
| `/AddNewContestHost` | Start process to request new host. Members submit username & keyword. |
| `/SeeHostRequest` | View pending host requests. |
| `/ApproveContestHost <VJudgeUsername>` | Approve a pending host request. |
| `/ChangeKeyword <username> <newKeyword>` | Change host keyword for contest filtering. |
| `/RemoveHost <username>` | Remove an approved host. |

---

## Workflow

1. Add the bot to your Telegram group as admin.  
2. If **no host exists**, bot will prompt admins to add at least one host.  
3. Members can request to become a host by providing:
   - VJudge username  
   - Contest keyword/phrase  
4. Admins approve host requests via `/ApproveContestHost <username>`.  
5. Approved hosts’ contests are tracked automatically.  
6. Bot sends **instant notifications**:
   - First problem solved in contest  
   - Leader changes (Rank #1)  
7. Daily summary of top ranks is sent automatically.  

---

## Hosting (Free Option Using Render)

1. Create a GitHub repository with:
   - `bot.py`  
   - `requirements.txt`  
   - `Procfile`  
2. Go to [Render.com](https://render.com) → **New Web Service** → Connect GitHub repo.  
3. Runtime: Python 3.11+  
4. Add **Environment Variables**:  
   - `BOT_TOKEN = <Telegram Bot Token>`  
5. Start Command: `python bot.py`  
6. Deploy → The bot runs **24/7**, prompting admins to add at least one host if none exist.  

---

## Notes

- Only **admins** can approve hosts, change keywords, or remove hosts.  
- Supports multiple Telegram groups with independent hosts and contests.  
- State is saved in `state.json` to persist between restarts.  
- Polling interval and daily summary time can be adjusted in `bot.py`.

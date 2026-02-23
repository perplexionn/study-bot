import discord
from discord import app_commands, ui
from datetime import datetime
import json
import os

intents = discord.Intents.default()
synced = False
ADMIN_ROLE_ID = 1400731266239696916  # Replace this with your admin role
QUESTION_FINISHERS_CHANNEL_ID = 1463907056573616299

# 1️⃣ Folder where all JSON files will be stored
DATA_FOLDER = "data"
os.makedirs(DATA_FOLDER, exist_ok=True)


class Bot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        guild = discord.Object(id=1384482128883879956)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        print("Slash commands synced")

bot = Bot()
tree = bot.tree

# =========================
# DATA HELPERS
# =========================

def load_data(guild_id: int):
    filename = os.path.join(DATA_FOLDER, f"study_data_{guild_id}.json")
    try:
        with open(filename, "r") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {
            "date": str(datetime.now().date()),
            "users": {},
            "questions": {"current_code": None, "date": str(datetime.now().date()), "stars": 0, "month": datetime.now().strftime("%Y-%m")}
        }

    data.setdefault("users", {})
    data.setdefault("questions", {"current_code": None, "date": str(datetime.now().date()), "stars": 0, "month": datetime.now().strftime("%Y-%m")})

    today = str(datetime.now().date())
    if data.get("date") != today:
        data["date"] = today

        # 🔁 DAILY RESET — STUDY DATA ONLY
        for user in data["users"].values():
            user["total_minutes"] = 0
            user["subjects"] = []

    # Monthly reset for QOTD stars
    current_month = datetime.now().strftime("%Y-%m")
    last_month = data["questions"].get("month")
    if last_month != current_month:
        data["questions"]["month"] = current_month
        for user in data["users"].values():
            if "qotd" in user:
                user["qotd"]["monthly_stars"] = 0
                user["qotd"]["solved_questions"] = 0

    return data


def load_data_extended(guild_id: int):
    filename = os.path.join(DATA_FOLDER, f"study_data_{guild_id}.json")
    try:
        with open(filename, "r") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {
            "date": str(datetime.now().date()),
            "users": {},
            "questions": {"current_code": None, "date": str(datetime.now().date())}
        }

    data.setdefault("users", {})
    data.setdefault("questions", {"current_code": None, "date": str(datetime.now().date())})

    today = str(datetime.now().date())
    if data["questions"].get("date") != today:
        data["questions"]["current_code"] = None
        data["questions"]["date"] = today

    current_month = datetime.now().strftime("%Y-%m")
    last_month = data["questions"].get("month")

    if last_month != current_month:
        data["questions"]["month"] = current_month
        for user in data["users"].values():
            if "qotd" in user:
                user["qotd"]["monthly_stars"] = 0

    return data


def save_data(guild_id: int, data):
    filename = os.path.join(DATA_FOLDER, f"study_data_{guild_id}.json")
    with open(filename, "w") as f:
        json.dump(data, f, indent=2)


def format_time(minutes):
    h = minutes // 60
    m = minutes % 60
    if h and m:
        return f"{h}h {m}m"
    if h:
        return f"{h}h"
    return f"{m}m"


def ensure_study_user(data, user_id, username):
    user = data["users"].setdefault(user_id, {"username": username})
    user.setdefault("total_minutes", 0)
    user.setdefault("subjects", [])
    return user

class StudyModal(ui.Modal, title="Log your study session"):
    hours = ui.TextInput(
        label="How many hours did you study?",
        placeholder="Enter a number between 0-12",
        required=True,
        max_length=2
    )

    minutes = ui.TextInput(
        label="And how many minutes?",
        placeholder="Enter a number between 0-59",
        required=False,
        max_length=2
    )

    subject = ui.TextInput(
        label="What subject did you study?",
        placeholder="e.g. Math, English, Physics",
        required=True,
        max_length=50
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            h = int(self.hours.value)
            if h < 0 or h > 12:
                await interaction.response.send_message("Hours must be between 0 and 12", ephemeral=True)
                return
        except ValueError:
            await interaction.response.send_message("Hours must be a number", ephemeral=True)
            return

        m = 0
        if self.minutes.value:
            try:
                m = int(self.minutes.value)
                if m < 0 or m > 59:
                    await interaction.response.send_message("Minutes must be between 0 and 59", ephemeral=True)
                    return
            except ValueError:
                await interaction.response.send_message("Minutes must be a number", ephemeral=True)
                return

        if h == 0 and m == 0:
            await interaction.response.send_message("You need to enter some study time", ephemeral=True)
            return

        total_minutes = (h * 60) + m
        subject = self.subject.value

        data = load_data(interaction.guild.id)
        user_id = str(interaction.user.id)

        if user_id not in data["users"]:
            data["users"][user_id] = {
                "username": interaction.user.name,
                "total_minutes": 0,
                "subjects": []
            }

        user_data = data["users"].setdefault(user_id, {})
        user_data.setdefault("username", interaction.user.name)
        user_data.setdefault("total_minutes", 0)
        user_data.setdefault("subjects", [])
        user_data["total_minutes"] += total_minutes

        # check if subject already exists (case insensitive)
        subject_lower = subject.lower()
        existing_subject = None
        for s in data["users"][user_id]["subjects"]:
            if s["name"].lower() == subject_lower:
                existing_subject = s
                break

        if existing_subject:
            existing_subject["minutes"] += total_minutes
        else:
            data["users"][user_id]["subjects"].append({"name": subject, "minutes": total_minutes})

        save_data(interaction.guild.id, data)  # ✅ fixed

        # Build embed
        user_subjects = data["users"][user_id]["subjects"]
        user_total = data["users"][user_id]["total_minutes"]

        embed = discord.Embed(
            title="Study Session Logged!",
            color=discord.Color.green()
        )

        if len(user_subjects) > 1:
            subjects_str = ", ".join(s["name"] for s in user_subjects)
            embed.description = f"{interaction.user.mention} has studied **{subjects_str}** today"
            embed.add_field(name="Total Time Today", value=format_time(user_total), inline=True)
        else:
            embed.description = f"{interaction.user.mention} has finished studying **{subject}**"
            embed.add_field(name="Time", value=format_time(total_minutes), inline=True)
            embed.add_field(name="Total Today", value=format_time(user_total), inline=True)

        # ✅ ALWAYS RUNS — leaderboard
        sorted_users = sorted(
            [(uid, u) for uid, u in data["users"].items() if u.get("total_minutes", 0) > 0],
            key=lambda x: x[1]["total_minutes"],
            reverse=True
        )


        leaderboard_lines = []
        for i, (uid, user_data) in enumerate(sorted_users, 1):
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, "")
            subjects_str = ", ".join(s.get("name", "") for s in user_data.get("subjects", []))
            if i <= 3:
                leaderboard_lines.append(f"{medal} **{user_data.get('username','Unknown')}**\n{subjects_str} ({format_time(user_data.get('total_minutes', 0))})")
            else:
                leaderboard_lines.append(f"**{i}.** **{user_data.get('username','Unknown')}**\n{subjects_str} ({format_time(user_data.get('total_minutes', 0))})")

        embed.add_field(name="Today's Leaderboard", value="\n".join(leaderboard_lines), inline=False)
        embed.set_footer(text=f"Keep up the great work!")
        embed.timestamp = datetime.now()

        await interaction.response.send_message(embed=embed)

@bot.event
async def on_ready():
    print(f"{bot.user} is online and ready")

@tree.command(name="studysubmit", description="Log that you finished studying")
async def studysubmit(interaction: discord.Interaction):
    await interaction.response.send_modal(StudyModal())

@tree.command(name="leaderboard", description="See who studied today")
async def leaderboard(interaction: discord.Interaction):
    data = load_data(interaction.guild.id)
    save_data(interaction.guild.id, data)  # ✅ fixed

    if not data["users"]:
        embed = discord.Embed(
            title="Study Leaderboard",
            description="Nobody has studied today yet. Be the first!",
            color=discord.Color.orange()
        )
        await interaction.response.send_message(embed=embed)
        return

    sorted_users = sorted(
        [(uid, u) for uid, u in data["users"].items() if u.get("total_minutes", 0) > 0],
        key=lambda x: x[1]["total_minutes"],
        reverse=True
    )

    embed = discord.Embed(
        title="Study Leaderboard",
        color=discord.Color.blue()
    )

    leaderboard_lines = []
    for i, (uid, user_data) in enumerate(sorted_users, 1):
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, "")
        subjects_str = ", ".join(s["name"] for s in user_data["subjects"])
        if i <= 3:
            leaderboard_lines.append(f"{medal} **{user_data['username']}**\n{subjects_str} ({format_time(user_data['total_minutes'])})")
        else:
            leaderboard_lines.append(f"**{i}.** **{user_data['username']}**\n{subjects_str} ({format_time(user_data['total_minutes'])})")

    embed.description = "\n".join(leaderboard_lines)
    embed.set_footer(text=f"Date: {data['date']}")
    embed.timestamp = datetime.now()

    await interaction.response.send_message(embed=embed)

@tree.command(name="removeuser", description="Remove a user from the leaderboard (Admin only)")
@app_commands.describe(user="The user to remove from the leaderboard")
async def removeuser(interaction: discord.Interaction, user: discord.Member):
    has_admin = any(role.id == ADMIN_ROLE_ID for role in interaction.user.roles)
    if not has_admin:
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return

    data = load_data(interaction.guild.id)
    save_data(interaction.guild.id, data)  # ✅ fixed
    user_id = str(user.id)

    if user_id not in data["users"]:
        await interaction.response.send_message(f"{user.mention} is not on the leaderboard.", ephemeral=True)
        return

    del data["users"][user_id]
    save_data(interaction.guild.id, data)  # ✅ fixed

    embed = discord.Embed(
        title="User Removed",
        description=f"{user.mention} has been removed from today's leaderboard.",
        color=discord.Color.red()
    )
    embed.timestamp = datetime.now()

    await interaction.response.send_message(embed=embed)

@tree.command(name="removesubject", description="Remove a subject from a user (Admin only)")
@app_commands.describe(user="The user to remove the subject from", subject="The subject to remove")
async def removesubject(interaction: discord.Interaction, user: discord.Member, subject: str):
    has_admin = any(role.id == ADMIN_ROLE_ID for role in interaction.user.roles)
    if not has_admin:
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return

    data = load_data_extended(interaction.guild.id)
    save_data(interaction.guild.id, data)  # ✅ fixed
    user_id = str(user.id)

    if user_id not in data["users"]:
        await interaction.response.send_message(f"{user.mention} is not on the leaderboard.", ephemeral=True)
        return

    user_subjects = data["users"][user_id]["subjects"]

    subject_lower = subject.lower()
    found = False
    minutes_to_remove = 0
    for i, s in enumerate(user_subjects):
        if s["name"].lower() == subject_lower:
            minutes_to_remove = s["minutes"]
            user_subjects.pop(i)
            found = True
            break

    if not found:
        await interaction.response.send_message(f"{user.mention} doesn't have **{subject}** logged today.", ephemeral=True)
        return

    data["users"][user_id]["total_minutes"] -= minutes_to_remove

    if not user_subjects:
        del data["users"][user_id]
        description = f"Removed **{subject}** ({format_time(minutes_to_remove)}) from {user.mention}. They have no subjects left and were removed from the leaderboard."
    else:
        data["users"][user_id]["subjects"] = user_subjects
        remaining = ", ".join(s["name"] for s in user_subjects)
        description = f"Removed **{subject}** ({format_time(minutes_to_remove)}) from {user.mention}.\nRemaining subjects: {remaining}"

    save_data(interaction.guild.id, data)  # ✅ fixed

    embed = discord.Embed(
        title="Subject Removed",
        description=description,
        color=discord.Color.orange()
    )
    embed.timestamp = datetime.now()

    await interaction.response.send_message(embed=embed)

@tree.command(name="redeem", description="Redeem today's Question of the Day code")
@app_commands.describe(code="The code for today's question")
async def redeem(interaction: discord.Interaction, code: str):
    user_id = str(interaction.user.id)
    data = load_data_extended(interaction.guild.id)
    save_data(interaction.guild.id, data)  # ✅ fixed

    if not data["questions"].get("current_code"):
        await interaction.response.send_message(
            "There is no active Question of the Day right now.",
            ephemeral=True
        )
        return

    if user_id not in data["users"]:
        data["users"][user_id] = {
            "username": interaction.user.name,
            "qotd": {"solved_questions": 0, "solved_today": False}
        }
    else:
        data["users"][user_id].setdefault("qotd", {"solved_questions": 0, "solved_today": False})

    user_qotd = data["users"][user_id]["qotd"]

    if user_qotd.get("solved_today", False):
        await interaction.response.send_message(
            "You already redeemed today’s Question of the Day.",
            ephemeral=True
        )
        return

    today = str(datetime.now().date())
    if data["questions"].get("date") != today:
        await interaction.response.send_message(
            "There is no active Question of the Day right now.",
            ephemeral=True
        )
        return

    if code != data["questions"].get("current_code"):
        await interaction.response.send_message(
            "Incorrect code.",
            ephemeral=True
        )
        return

    user_qotd["solved_questions"] += 1
    user_qotd["solved_today"] = True

    stars = data["questions"].get("stars", 0)

    user_qotd.setdefault("monthly_stars", 0)
    user_qotd.setdefault("lifetime_stars", 0)

    user_qotd["monthly_stars"] += stars
    user_qotd["lifetime_stars"] += stars

    save_data(interaction.guild.id, data)  # ✅ fixed

    channel = bot.get_channel(QUESTION_FINISHERS_CHANNEL_ID)
    if channel:
        solve_time = datetime.now().strftime("%d %b %Y, %H:%M")
        await channel.send(f"{interaction.user.mention} has finished the question of the day at **{solve_time}**!")

    await interaction.response.send_message(
        f"🎉 Congrats! You solved the Question of the Day",
        ephemeral=True
    )

@tree.command(name="removeqotduser", description="Remove a user's QOTD progress (Admin only)")
@app_commands.checks.has_role(ADMIN_ROLE_ID)
@app_commands.describe(user="User to remove QOTD progress from")
async def removeqotduser(interaction: discord.Interaction, user: discord.Member):
    has_admin = any(role.id == ADMIN_ROLE_ID for role in interaction.user.roles)
    if not has_admin:
        await interaction.response.send_message(
            "You don't have permission to use this command.",
            ephemeral=True
        )
        return

    data = load_data_extended(interaction.guild.id)
    save_data(interaction.guild.id, data)  # ✅ fixed
    user_id = str(user.id)

    if user_id not in data["users"]:
        await interaction.response.send_message(
            f"{user.mention} has no data recorded.",
            ephemeral=True
        )
        return

    user_qotd = data["users"][user_id].get("qotd", {"solved_questions": 0, "solved_today": False})

    if user_qotd.get("solved_questions", 0) == 0:
        await interaction.response.send_message(
            f"{user.mention} has no QOTD progress to remove.",
            ephemeral=True
        )
        return

    removed_count = user_qotd["solved_questions"]
    user_qotd["solved_questions"] = 0
    user_qotd["solved_today"] = False

    user_qotd["solved_questions"] = 0
    user_qotd["solved_today"] = False
    user_qotd["monthly_stars"] = 0
    user_qotd["lifetime_stars"] = 0

    data["users"][user_id]["qotd"] = user_qotd

    save_data(interaction.guild.id, data)  # ✅ fixed

    embed = discord.Embed(
        title="QOTD Progress Reset",
        description=f"Removed **{removed_count}** solved QOTD(s) from {user.mention}.",
        color=discord.Color.red()
    )
    embed.timestamp = datetime.now()

    await interaction.response.send_message(embed=embed)

@tree.command(
    name="setqotd",
    description="Set today's Question of the Day (Admin only)"
)
@app_commands.checks.has_role(ADMIN_ROLE_ID)
@app_commands.describe(
    code="The correct answer/code for today's QOTD",
    stars="Difficulty: number of stars (1–6)"
)
async def setqotd(
    interaction: discord.Interaction,
    code: str,
    stars: int
):
    # Validate stars
    if not 1 <= stars <= 6:
        await interaction.response.send_message(
            "Stars must be between 1 and 6.",
            ephemeral=True
        )
        return

    data = load_data_extended(interaction.guild.id)

    today = str(datetime.now().date())
    month = datetime.now().strftime("%Y-%m")

    # Save QOTD info
    data.setdefault("questions", {})
    data["questions"]["current_code"] = code
    data["questions"]["date"] = today
    data["questions"]["stars"] = stars
    data["questions"]["month"] = month

    # Reset solved_today for all users
    for user in data["users"].values():
        user.setdefault("qotd", {})
        user["qotd"]["solved_today"] = False

    save_data(interaction.guild.id, data)

    # Send confirmation
    embed = discord.Embed(
        title="QOTD Set Successfully ⭐",
        description=f"Today's code: **{code}**\nDifficulty: {'⭐' * stars}",
        color=discord.Color.green()
    )
    embed.timestamp = datetime.now()

    await interaction.response.send_message(embed=embed)

@tree.command(name="monthlystarsleaderboard", description="See the monthly QOTD stars leaderboard")
async def starsleaderboard(interaction: discord.Interaction):
    data = load_data_extended(interaction.guild.id)

    users = []
    for u in data["users"].values():
        if "qotd" not in u:
            continue

        stars = u["qotd"].get("monthly_stars", 0)
        if stars <= 0:
            continue

        # IMPORTANT: timestamp must exist
        first_time = u["qotd"].get("first_star_time", float("inf"))

        users.append((
            u["username"],
            stars,
            first_time
        ))

    if not users:
        await interaction.response.send_message(
            "No stars have been earned this month yet ⭐",
            ephemeral=True
        )
        return

    # ⭐ Sort by:
    # 1) stars (descending)
    # 2) who earned stars FIRST (ascending time)
    users.sort(key=lambda x: (-x[1], x[2]))

    lines = []
    for i, (name, stars, _) in enumerate(users, 1):
        rank = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i:>2}.")
        lines.append(f"{rank}  {name:<18} ⭐ {stars}")

    embed = discord.Embed(
        title="⭐ Monthly QOTD Stars Leaderboard",
        description="```text\n" + "\n".join(lines) + "\n```",
        color=discord.Color.gold()
    )
    embed.timestamp = datetime.now()

    await interaction.response.send_message(embed=embed)


@tree.command(name="lifetimestarsleaderboard",description="See the all-time QOTD stars leaderboard")
async def lifetimestarsleaderboard(interaction: discord.Interaction):
    data = load_data_extended(interaction.guild.id)

    users = []
    for u in data["users"].values():
        if "qotd" not in u:
            continue

        stars = u["qotd"].get("lifetime_stars", 0)
        if stars <= 0:
            continue

        users.append((
            u["username"],
            stars
        ))

    if not users:
        await interaction.response.send_message(
            "No lifetime stars have been earned yet ⭐",
            ephemeral=True
        )
        return

    # ⭐ Sort by lifetime stars (descending)
    users.sort(key=lambda x: x[1], reverse=True)

    lines = []
    for i, (name, stars) in enumerate(users, 1):
        rank = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i:>2}.")
        lines.append(f"{rank}  {name:<18} ⭐ {stars}")

    embed = discord.Embed(
        title="🌟 Lifetime QOTD Stars Leaderboard",
        description="```text\n" + "\n".join(lines) + "\n```",
        color=discord.Color.purple()
    )
    embed.timestamp = datetime.now()

    await interaction.response.send_message(embed=embed)

import os
bot.run(os.getenv("TOKEN"))
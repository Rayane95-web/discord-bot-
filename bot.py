import discord
from discord import app_commands
from discord.ext import commands
from discord.ui import View, Button
import json
import os
import time
from datetime import timedelta

# -----------------------------
# CONFIG VIA ENVIRONMENT VARIABLES
# -----------------------------
TOKEN = os.environ.get("DISCORD_BOT_TOKEN")
OWNER_ID = int(os.environ.get("OWNER_ID"))
DATA_FILE = 'data.json'
SHOP_FILE = 'shop.json'

# -----------------------------
# LOAD / SAVE DATA
# -----------------------------
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {'users': {}}

def save_data(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def load_shop():
    if os.path.exists(SHOP_FILE):
        with open(SHOP_FILE, 'r') as f:
            return json.load(f)
    return {}

data = load_data()
shop = load_shop()

# -----------------------------
# BOT SETUP
# -----------------------------
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents)

# -----------------------------
# CONSTANTS
# -----------------------------
XP_PER_MESSAGE = 5
XP_PER_PURCHASE = 2
CREDITS_PER_MESSAGE = 5
LEVEL_XP = 100
LEVEL_UP_CREDITS = 50
COOLDOWN_SECONDS = 10
DAILY_CREDITS = 100
DAILY_COOLDOWN_HOURS = 24

# -----------------------------
# HELPERS
# -----------------------------
def short_number(num):
    abs_num = abs(num)
    if abs_num >= 1_000_000_000_000_000_000_000_000: return "∞"
    if abs_num >= 1_000_000_000_000_000_000: return f"{num/1_000_000_000_000_000_000:.1f}S"
    if abs_num >= 1_000_000_000_000_000: return f"{num/1_000_000_000_000_000:.1f}s"
    if abs_num >= 1_000_000_000_000: return f"{num/1_000_000_000_000:.1f}t"
    if abs_num >= 1_000_000_000: return f"{num/1_000_000_000:.1f}b"
    if abs_num >= 1_000_000: return f"{num/1_000_000:.1f}m"
    if abs_num >= 1_000: return f"{num/1_000:.1f}k"
    return str(num)

def get_user_data(user_id):
    if str(user_id) not in data['users']:
        data['users'][str(user_id)] = {'credits':0,'xp':0,'level':1,'last_message':0,'inventory':[],'last_daily':0}
    return data['users'][str(user_id)]

def save_user_data(user_id, user_data):
    data['users'][str(user_id)] = user_data
    save_data(data)

def calculate_level(xp):
    return (xp // LEVEL_XP) + 1

def create_embed(title, description, color=0xFFD700, image=None):
    embed = discord.Embed(title=title, description=description, color=color)
    if image:
        embed.set_image(url=image)
    embed.set_footer(text="Champcoin Bot")
    return embed

# -----------------------------
# EVENTS
# -----------------------------
@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')
    try:
        await bot.tree.sync()
        print("Commands synced!")
    except Exception as e:
        print(e)

@bot.event
async def on_message(message):
    if message.author.bot: return
    user_id = message.author.id
    user_data = get_user_data(user_id)
    current_time = time.time()
    if current_time - user_data['last_message'] < COOLDOWN_SECONDS: return
    user_data['xp'] += XP_PER_MESSAGE
    user_data['credits'] += CREDITS_PER_MESSAGE
    user_data['last_message'] = current_time
    new_level = calculate_level(user_data['xp'])
    if new_level > user_data['level']:
        user_data['level'] = new_level
        user_data['credits'] += LEVEL_UP_CREDITS
        embed = create_embed("🎉 Level Up!", f"{message.author.mention} leveled up to **{new_level}**! +{LEVEL_UP_CREDITS} credits.")
        await message.channel.send(embed=embed)
    save_user_data(user_id, user_data)

# -----------------------------
# PAGINATOR CLASS
# -----------------------------
class Paginator(View):
    def __init__(self, items, title=""):
        super().__init__(timeout=None)
        self.items = items
        self.page = 0
        self.title = title
        self.max_page = (len(items) - 1) // 5

    async def update_message(self, interaction):
        start = self.page * 5
        end = start + 5
        embed = discord.Embed(title=self.title, color=0xFFD700)
        for id, item in list(self.items.items())[start:end]:
            embed.add_field(name=f"{id}: {item['name']} - {item['price']} credits",
                            value=f"{item['desc']} ({item.get('rarity','common')})", inline=False)
            if item.get('image'):
                embed.set_image(url=item['image'])
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="⬅️", style=discord.ButtonStyle.primary)
    async def previous(self, interaction, button):
        if self.page > 0:
            self.page -= 1
            await self.update_message(interaction)
        else:
            await interaction.response.defer()

    @discord.ui.button(label="➡️", style=discord.ButtonStyle.primary)
    async def next(self, interaction, button):
        if self.page < self.max_page:
            self.page += 1
            await self.update_message(interaction)
        else:
            await interaction.response.defer()

# -----------------------------
# COMMANDS
# -----------------------------
@bot.tree.command(name="balance", description="Check your credits balance")
async def balance(interaction: discord.Interaction):
    user_data = get_user_data(interaction.user.id)
    embed = create_embed("💰 Balance", f"{interaction.user.mention}, you have **{short_number(user_data['credits'])}** credits.")
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="pay", description="Send credits to another user")
@app_commands.describe(user="User to pay", amount="Amount of credits")
async def pay(interaction: discord.Interaction, user: discord.Member, amount: int):
    if amount <=0:
        await interaction.response.send_message("Amount must be positive.", ephemeral=True)
        return
    sender = get_user_data(interaction.user.id)
    if sender['credits'] < amount:
        await interaction.response.send_message("Not enough credits.", ephemeral=True)
        return
    receiver = get_user_data(user.id)
    sender['credits'] -= amount
    receiver['credits'] += amount
    save_user_data(interaction.user.id, sender)
    save_user_data(user.id, receiver)
    await interaction.response.send_message(f"✅ {interaction.user.mention} sent {short_number(amount)} credits to {user.mention}")

@bot.tree.command(name="senditem", description="Send an item to another user")
@app_commands.describe(user="User to send to", item_name="Name of the item")
async def senditem(interaction: discord.Interaction, user: discord.Member, item_name: str):
    sender = get_user_data(interaction.user.id)
    receiver = get_user_data(user.id)
    if item_name not in sender['inventory']:
        await interaction.response.send_message("You don’t have this item.", ephemeral=True)
        return
    sender['inventory'].remove(item_name)
    receiver['inventory'].append(item_name)
    save_user_data(interaction.user.id, sender)
    save_user_data(user.id, receiver)
    await interaction.response.send_message(f"✅ {interaction.user.mention} sent **{item_name}** to {user.mention}")

@bot.tree.command(name="daily", description="Claim daily credits")
async def daily(interaction: discord.Interaction):
    user_data = get_user_data(interaction.user.id)
    now = time.time()
    if now - user_data['last_daily'] < DAILY_COOLDOWN_HOURS*3600:
        remaining = timedelta(seconds=int((DAILY_COOLDOWN_HOURS*3600)-(now-user_data['last_daily'])))
        await interaction.response.send_message(f"Daily available in {remaining}.", ephemeral=True)
        return
    user_data['credits'] += DAILY_CREDITS
    user_data['last_daily'] = now
    save_user_data(interaction.user.id, user_data)
    embed = create_embed("📅 Daily Reward", f"{interaction.user.mention}, you claimed {short_number(DAILY_CREDITS)} credits!")
    await interaction.response.send_message(embed=embed)

# -----------------------------
# SHOP, BUY, INVENTORY, LEADERBOARD
# -----------------------------
# (Your existing shop, buy, inventory, leaderboard commands remain unchanged)

# -----------------------------
# ADMIN COMMANDS
# -----------------------------
# (Your existing admin commands remain unchanged)

bot.run(TOKEN)

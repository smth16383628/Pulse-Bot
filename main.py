import discord
from discord.ext import commands
from discord.ui import Button, View
import sqlite3
from datetime import datetime
import os

# Bot setup
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="/", intents=intents)

# Database setup
def init_db():
    conn = sqlite3.connect('pulse_users.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (discord_id INTEGER PRIMARY KEY, 
                  keys_remaining INTEGER,
                  tier TEXT,
                  purchase_date TEXT)''')
    conn.commit()
    conn.close()

init_db()

TIER_CONFIG = {
    "1month": {"keys": 1, "price": "3 USD"},
    "3month": {"keys": 3, "price": "6 USD"},
    "1year": {"keys": 12, "price": "17 USD"}
}

def assign_keys(discord_id, tier):
    """Assign keys to user based on tier"""
    conn = sqlite3.connect('pulse_users.db')
    c = conn.cursor()
    
    keys = TIER_CONFIG[tier]["keys"]
    date = datetime.now().strftime("%Y-%m-%d")
    
    # Check if user exists
    c.execute("SELECT * FROM users WHERE discord_id = ?", (discord_id,))
    user = c.fetchone()
    
    if user:
        # Update existing user
        new_total = user[1] + keys
        c.execute("UPDATE users SET keys_remaining = ?, tier = ?, purchase_date = ? WHERE discord_id = ?",
                 (new_total, tier, date, discord_id))
    else:
        # Create new user
        c.execute("INSERT INTO users VALUES (?, ?, ?, ?)",
                 (discord_id, keys, tier, date))
    
    conn.commit()
    conn.close()
    return keys

def use_key(discord_id):
    """Decrement user's key count"""
    conn = sqlite3.connect('pulse_users.db')
    c = conn.cursor()
    
    c.execute("SELECT keys_remaining FROM users WHERE discord_id = ?", (discord_id,))
    user = c.fetchone()
    
    if not user:
        return False, "You haven't purchased any keys yet!"
    
    if user[0] <= 0:
        return False, "You have no keys remaining! Purchase more in #pricing"
    
    # Decrement
    c.execute("UPDATE users SET keys_remaining = keys_remaining - 1 WHERE discord_id = ?",
             (discord_id,))
    conn.commit()
    
    # Get new count
    c.execute("SELECT keys_remaining FROM users WHERE discord_id = ?", (discord_id,))
    new_count = c.fetchone()[0]
    conn.close()
    
    return True, new_count

@bot.event
async def on_ready():
    print(f"✅ {bot.user} is online!")
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} command(s)")
    except Exception as e:
        print(e)

@bot.tree.command(name="assign", description="[ADMIN] Assign keys to a user")
async def assign(interaction: discord.Interaction, user: discord.User, tier: str):
    """Assign keys to user"""
    # Check if user is admin
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ You don't have permission!", ephemeral=True)
        return
    
    if tier not in TIER_CONFIG:
        await interaction.response.send_message(f"❌ Invalid tier! Use: 1month, 3month, or 1year", ephemeral=True)
        return
    
    keys = assign_keys(user.id, tier)
    
    embed = discord.Embed(
        title="✅ Keys Assigned!",
        description=f"**{user.mention}** received **{keys}** keys for **{tier}**\n\nThey can now use `/generate` to get their keys!",
        color=discord.Color.green()
    )
    
    await interaction.response.send_message(embed=embed)
    
    # DM user
    try:
        dm_embed = discord.Embed(
            title="🎉 You've been assigned keys!",
            description=f"You now have **{keys}** keys to generate!\n\nUse `/generate` to get your first key.",
            color=discord.Color.green()
        )
        await user.send(embed=dm_embed)
    except:
        pass

@bot.tree.command(name="generate", description="Generate a key from your allocation")
async def generate(interaction: discord.Interaction):
    """Generate a key for user"""
    await interaction.response.defer(ephemeral=True)
    
    # Check if user has keys
    conn = sqlite3.connect('pulse_users.db')
    c = conn.cursor()
    c.execute("SELECT keys_remaining FROM users WHERE discord_id = ?", (interaction.user.id,))
    user = c.fetchone()
    conn.close()
    
    if not user:
        await interaction.followup.send("❌ You haven't been assigned any keys yet! Contact an admin.", ephemeral=True)
        return
    
    if user[0] <= 0:
        await interaction.followup.send("❌ You have no keys remaining!", ephemeral=True)
        return
    
    # Use up one key
    success, new_count = use_key(interaction.user.id)
    
    # Generate a placeholder key
    import random
    import string
    key = ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))
    
    embed = discord.Embed(
        title="🔑 Your Key",
        description=f"```{key}```\nKeys remaining: **{new_count}**",
        color=discord.Color.blue()
    )
    embed.set_footer(text="Don't share this key!")
    
    await interaction.followup.send(embed=embed, ephemeral=True)

@bot.tree.command(name="mykeys", description="Check your remaining keys")
async def mykeys(interaction: discord.Interaction):
    """Check user's remaining keys"""
    conn = sqlite3.connect('pulse_users.db')
    c = conn.cursor()
    c.execute("SELECT keys_remaining, tier, purchase_date FROM users WHERE discord_id = ?", (interaction.user.id,))
    user = c.fetchone()
    conn.close()
    
    if not user:
        embed = discord.Embed(
            title="No Purchase Found",
            description="You haven't purchased any keys yet!\n\nCheck #pricing to buy!",
            color=discord.Color.red()
        )
    else:
        keys, tier, date = user
        embed = discord.Embed(
            title="📊 Your Keys",
            description=f"**Keys Remaining:** {keys}\n**Tier:** {tier}\n**Purchase Date:** {date}",
            color=discord.Color.green()
        )
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

@bot.tree.command(name="balance", description="[ADMIN] Check user's key balance")
async def balance(interaction: discord.Interaction, user: discord.User):
    """Check user's balance"""
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ You don't have permission!", ephemeral=True)
        return
    
    conn = sqlite3.connect('pulse_users.db')
    c = conn.cursor()
    c.execute("SELECT keys_remaining, tier, purchase_date FROM users WHERE discord_id = ?", (user.id,))
    user_data = c.fetchone()
    conn.close()
    
    if not user_data:
        embed = discord.Embed(
            title="No Purchase",
            description=f"{user.mention} hasn't purchased anything yet.",
            color=discord.Color.red()
        )
    else:
        keys, tier, date = user_data
        embed = discord.Embed(
            title=f"{user.name}'s Balance",
            description=f"**Keys Remaining:** {keys}\n**Tier:** {tier}\n**Purchase Date:** {date}",
            color=discord.Color.blue()
        )
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

# Run bot with environment variable fallback
TOKEN = os.getenv("DISCORD_TOKEN", "MTUwMTU0ODU4Njk4OTY0OTkzMQ.Gl_8zT.e_2dOlfYhdWPqXtkK7dHOz8J59XEYhiobPPpk8")
bot.run(TOKEN)

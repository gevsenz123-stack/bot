import discord
from discord.ext import commands
from discord import app_commands, Interaction, ui
import json, os, asyncio

# =============================
# CONFIGURATION SECTION
# =============================

CONFIG = {
    "token": "MTQzNTUxNzA2NjgzNTkyMzEwNg.G-0ZO9.9Fuu-rZHPH2LXdySEddpxTsdj_iARd3g19vgE0",  # 🔒 Replace with your real token
    "chef_role": "Chef",
    "customer_role": "Customer",
    "channels": {
        "order_here": "order-here",
        "open_close": "open-close",
        "vouches": "vouches",
        "canada_tickets": "canada tickets",
        "us_tickets": "US tickets"
    }
}

orders_file = "orders.json"
store_file = "store.json"

# =============================
# UTILS
# =============================

def load_json(filename, default):
    if not os.path.exists(filename):
        with open(filename, 'w') as f:
            json.dump(default, f, indent=4)
    with open(filename, 'r') as f:
        return json.load(f)

def save_json(filename, data):
    with open(filename, 'w') as f:
        json.dump(data, f, indent=4)

orders = load_json(orders_file, {})
store = load_json(store_file, {"open": False})

def make_embed(title, description=None, color=discord.Color.blurple()):
    return discord.Embed(title=title, description=description, color=color)

# =============================
# BOT SETUP
# =============================

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# =============================
# AUTO ROLE ASSIGNMENT
# =============================

@bot.event
async def on_member_join(member):
    role = discord.utils.get(member.guild.roles, name=CONFIG["customer_role"])
    if role:
        await member.add_roles(role)
        print(f"Assigned {role.name} to {member}")
    else:
        print("⚠️ 'Customer' role not found. Please create it.")

# =============================
# STORE OPEN/CLOSE
# =============================

@bot.command()
@commands.has_role(CONFIG["chef_role"])
async def openstore(ctx):
    store["open"] = True
    save_json(store_file, store)

    # Find the open-close channel (works even if renamed)
    channel = (
        discord.utils.get(ctx.guild.text_channels, name=CONFIG["channels"]["open_close"])
        or discord.utils.get(ctx.guild.text_channels, name="🟢・open")
        or discord.utils.get(ctx.guild.text_channels, name="🔴・closed")
    )

    if channel:
        try:
            await channel.edit(name="🟢・open")
            await channel.send("🟢 Store is now **OPEN** for orders!")
        except Exception as e:
            await ctx.send(f"⚠️ Failed to rename channel: {e}")
    else:
        await ctx.send("❌ Couldn't find the open-close channel.")

@bot.command()
@commands.has_role(CONFIG["chef_role"])
async def closestore(ctx):
    store["open"] = False
    save_json(store_file, store)

    channel = (
        discord.utils.get(ctx.guild.text_channels, name=CONFIG["channels"]["open_close"])
        or discord.utils.get(ctx.guild.text_channels, name="🟢・open")
        or discord.utils.get(ctx.guild.text_channels, name="🔴・closed")
    )

    if channel:
        try:
            await channel.edit(name="🔴・closed")
            await channel.send("🔴 Store is now **CLOSED** for orders!")
        except Exception as e:
            await ctx.send(f"⚠️ Failed to rename channel: {e}")
    else:
        await ctx.send("❌ Couldn't find the open-close channel.")

# =============================
# ORDER PANEL BUTTONS
# =============================

class OrderButtons(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="$25 Off", style=discord.ButtonStyle.green)
    async def off25(self, interaction: Interaction, button: discord.ui.Button):
        await start_order(interaction, "25OFF")

    @discord.ui.button(label="$20 Off", style=discord.ButtonStyle.green)
    async def off20(self, interaction: Interaction, button: discord.ui.Button):
        await start_order(interaction, "20OFF")

    @discord.ui.button(label="$20 Off Canada (CA)", style=discord.ButtonStyle.green)
    async def off20ca(self, interaction: Interaction, button: discord.ui.Button):
        await start_order(interaction, "20OFF_CA")

    @discord.ui.button(label="$30 Off Canada (CA) Pickup", style=discord.ButtonStyle.green)
    async def off30ca(self, interaction: Interaction, button: discord.ui.Button):
        await start_order(interaction, "30OFF_CA_PICKUP")

async def start_order(interaction: Interaction, discount_type: str):
    if not store["open"]:
        await interaction.response.send_message("🔴 The store is currently closed. Please wait until it opens again!", ephemeral=True)
        return
    modal = OrderModal(discount_type)
    await interaction.response.send_modal(modal)

# =============================
# ORDER MODAL FORM
# =============================

class OrderModal(ui.Modal, title="🍔 Place Your Order"):
    def __init__(self, discount_type):
        super().__init__()
        self.discount_type = discount_type
        self.add_item(ui.TextInput(label="Your Name", placeholder="John Doe"))
        self.add_item(ui.TextInput(label="Your Uber Eats Link", placeholder="Paste your Uber Eats order link here"))
        self.add_item(ui.TextInput(label="Country (CA or US)", placeholder="CA or US", max_length=2))
        self.add_item(ui.TextInput(label="Any Special Instructions", style=discord.TextStyle.paragraph, required=False))

    async def on_submit(self, interaction: Interaction):
        user = interaction.user
        name = self.children[0].value
        uber_link = self.children[1].value
        country = self.children[2].value.upper()
        notes = self.children[3].value

        category_name = CONFIG["channels"]["canada_tickets"] if country == "CA" else CONFIG["channels"]["us_tickets"]
        category = discord.utils.get(interaction.guild.categories, name=category_name)
        if not category:
            await interaction.response.send_message(f"❌ Ticket category '{category_name}' not found!", ephemeral=True)
            return

        ticket_channel = await interaction.guild.create_text_channel(
            name=f"{user.name}-order",
            category=category,
            topic=f"Order for {user.name} | Discount: {self.discount_type}"
        )

        orders[str(ticket_channel.id)] = {
            "user": user.id,
            "discount": self.discount_type,
            "name": name,
            "uber_link": uber_link,
            "country": country,
            "notes": notes,
            "status": "Received"
        }
        save_json(orders_file, orders)

        await ticket_channel.set_permissions(user, read_messages=True, send_messages=True)
        await ticket_channel.set_permissions(interaction.guild.default_role, read_messages=False)
        chef_role = discord.utils.get(interaction.guild.roles, name=CONFIG["chef_role"])
        if chef_role:
            await ticket_channel.set_permissions(chef_role, read_messages=True, send_messages=True)

        embed = make_embed(
            "🧾 New Order Received!",
            f"**Name:** {name}\n"
            f"**Discount:** {self.discount_type}\n"
            f"**Uber Link:** {uber_link}\n"
            f"**Country:** {country}\n"
            f"**Notes:** {notes}\n"
            f"**Status:** Received"
        )
        order_message = await ticket_channel.send(
            f"{user.mention} | <@&{chef_role.id}>",
            embed=embed
        )

        # Chef-only buttons
        view = ChefControl(ticket_channel.id, order_message.id)
        await ticket_channel.send(f"<@&{chef_role.id}> 👨‍🍳 **Chef Controls:**", view=view)

        await interaction.response.send_message(f"✅ Ticket created: {ticket_channel.mention}", ephemeral=True)

# =============================
# CHEF CONTROL BUTTONS
# =============================

class ChefControl(discord.ui.View):
    def __init__(self, ticket_id, order_message_id):
        super().__init__(timeout=None)
        self.ticket_id = ticket_id
        self.order_message_id = order_message_id

    @discord.ui.button(label="Prepare", style=discord.ButtonStyle.primary)
    async def prepare(self, interaction: Interaction, button: discord.ui.Button):
        await self.update_status(interaction, "Preparing")

    @discord.ui.button(label="Out for Delivery", style=discord.ButtonStyle.blurple)
    async def out_for_delivery(self, interaction: Interaction, button: discord.ui.Button):
        await self.update_status(interaction, "Out for Delivery")

    @discord.ui.button(label="Delivered", style=discord.ButtonStyle.green)
    async def delivered(self, interaction: Interaction, button: discord.ui.Button):
        await self.update_status(interaction, "Delivered")
        await prompt_vouch(interaction, self.ticket_id)

    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.red)
    async def close(self, interaction: Interaction, button: discord.ui.Button):
        await self.close_ticket(interaction)

    async def update_status(self, interaction: Interaction, status: str):
        if CONFIG["chef_role"] not in [r.name for r in interaction.user.roles]:
            await interaction.response.send_message("❌ Only Chefs can change the status.", ephemeral=True)
            return

        orders[str(self.ticket_id)]["status"] = status
        save_json(orders_file, orders)

        channel = interaction.channel
        try:
            msg = await channel.fetch_message(self.order_message_id)
            embed = msg.embeds[0]
            lines = embed.description.split("\n")
            for i, line in enumerate(lines):
                if line.startswith("**Status:**"):
                    lines[i] = f"**Status:** {status}"
            embed.description = "\n".join(lines)
            await msg.edit(embed=embed)

            await channel.send(f"📦 **Order status updated to:** {status}")
        except Exception as e:
            print("Error updating order status:", e)

        await interaction.response.send_message(f"✅ Status updated to **{status}**!", ephemeral=True)

    async def close_ticket(self, interaction: Interaction):
        if CONFIG["chef_role"] not in [r.name for r in interaction.user.roles]:
            await interaction.response.send_message("❌ Only Chefs can close tickets.", ephemeral=True)
            return
        channel = interaction.channel
        await channel.send("🔒 Ticket closed by Chef. Deleting soon...")
        await asyncio.sleep(3)
        await channel.delete()
        orders.pop(str(self.ticket_id), None)
        save_json(orders_file, orders)

# =============================
# VOUCH SYSTEM
# =============================

async def prompt_vouch(interaction: Interaction, ticket_id):
    user_id = orders[str(ticket_id)]["user"]
    user = await bot.fetch_user(user_id)
    try:
        await user.send("📸 Please send a photo and a short vouch message for your order! Reply to this message with your image and text.")
    except:
        await interaction.followup.send("❌ Couldn't DM the user for a vouch.", ephemeral=True)

@bot.event
async def on_message(message):
    if message.guild is None and message.attachments and message.content:
        embed = make_embed("🧾 New Customer Vouch", f"**User:** {message.author}\n**Message:** {message.content}")
        embed.set_image(url=message.attachments[0].url)
        for guild in bot.guilds:
            vouch_channel = discord.utils.get(guild.text_channels, name=CONFIG["channels"]["vouches"])
            if vouch_channel:
                await vouch_channel.send(embed=embed)
    await bot.process_commands(message)

# =============================
# ORDER PANEL SETUP
# =============================

@bot.command()
@commands.has_role(CONFIG["chef_role"])
async def setup(ctx):
    """Post the main order panel"""
    order_channel = discord.utils.get(ctx.guild.text_channels, name=CONFIG["channels"]["order_here"])
    if not order_channel:
        await ctx.send("❌ Couldn't find the order-here channel.")
        return
    embed = make_embed("🍔 Order Panel", "Click a discount below to place your order.")
    view = OrderButtons()
    await order_channel.send(embed=embed, view=view)
    await ctx.send("✅ Order panel posted!")

# =============================
# BOT EVENTS
# =============================

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")
    print("Bot is online and ready to serve!")

# =============================
# RUN BOT
# =============================

bot.run(CONFIG["token"])

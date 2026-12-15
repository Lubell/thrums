# Install Thrums

Installing takes about five minutes. You copy one line into a window called the Terminal, press Enter, and wait. You only do this once; after that, Thrums opens from your applications menu like any other program.

**What you need:** a computer running Linux (for example Ubuntu, Linux Mint, Fedora or Debian) and an internet connection. Thrums does not run on Windows, Mac, phones or tablets yet.

## Step 1: Open the Terminal

The Terminal is a window where you type instructions instead of clicking. You will only use it for a minute.

- On **Ubuntu, Linux Mint, Fedora and most others**: hold down **Ctrl** and **Alt** and press **T**.
- If nothing happens: open your applications menu and search for **Terminal**.

A window opens with a short line of text and a blinking cursor. That is the Terminal, waiting for you.

## Step 2: Copy and paste the install line

1. Select the whole line below with your mouse, then copy it (right-click and choose **Copy**).

   ```
   curl -LsSf https://raw.githubusercontent.com/Lubell/thrums/main/install.sh | bash
   ```

2. Click inside the Terminal window.
3. Paste: right-click and choose **Paste**. (In the Terminal, Ctrl+V does not paste. Use right-click, or **Ctrl+Shift+V**.)
4. Press **Enter**.

## Step 3: Wait

Thrums downloads what it needs and sets itself up. The first time, this can take a few minutes. You will see messages like:

```
Installing Thrums
  This takes a few minutes the first time. Please leave this window open until it says it is done.

Step 2 of 3: downloading and installing Thrums

Step 3 of 3: adding Thrums to your applications menu
```

**If it asks a question.** On some computers Thrums needs one small extra piece of system software for its window. The installer then asks:

```
  Install it now? [y/N]
```

Type **y** and press **Enter**. It asks for your password: type the password you use to log in to the computer and press **Enter**. Nothing appears on screen while you type the password. That is normal, for your privacy.

## Step 4: Done

When you see this, Thrums is installed:

```
Thrums is installed.
  Open it from your applications menu: search for Thrums.
```

You can close the Terminal now.

## Step 5: Open Thrums

Open your applications menu, type **Thrums**, and click the Thrums icon. If you do not see it, log out of the computer and back in once, then look again.

When Thrums opens, you will see an empty draft:

![An empty Thrums window with grids for the threading, tie-up, treadling and drawdown](images/empty-window.png)

Next: **[Your first draft](first-draft.md)**.

---

## Updating Thrums

Run the same install line again (steps 1 to 4). It replaces your copy of Thrums with the newest release. Your drafts and settings are not touched.

## Removing Thrums

Open the Terminal and paste this line, then press Enter:

```
curl -LsSf https://raw.githubusercontent.com/Lubell/thrums/main/install.sh | bash -s -- --uninstall
```

Your drafts are not deleted. They stay wherever you saved them.

## If something goes wrong

**"curl: command not found"**
The install line uses a small program called curl, and your computer does not have it. Type this in the Terminal, press Enter, and type your password when asked:

```
sudo apt install curl
```

On Fedora: `sudo dnf install curl`. On Arch: `sudo pacman -S curl`. Then run the install line again.

**"Check your internet connection and try again"**
Make sure you are online (open a web page to check), then run the install line again. It is safe to run it as many times as you like.

**Thrums does not appear in the applications menu**
Log out and back in. If it is still missing, open the Terminal, type `~/.local/bin/thrums gui` and press Enter. If Thrums opens, the program is fine and only the menu entry is missing: run the install line once more.

**Thrums starts and closes straight away, or nothing happens**
The extra system library is probably missing. On Ubuntu, Linux Mint and Debian, type this in the Terminal, press Enter, and type your password:

```
sudo apt install libxcb-cursor0
```

On Fedora: `sudo dnf install xcb-util-cursor`. On Arch: `sudo pacman -S xcb-util-cursor`.

**Still stuck?** See **[When something goes wrong](help.md)** for how to ask for help. Copy the last few lines the Terminal showed into your message; they tell us exactly what happened.

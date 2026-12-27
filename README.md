<div align="center">

<h1>Check&amp;Ship</h1>

<p>A quick safety check for apps built with Lovable, Bolt, v0, Replit, or Cursor.</p>

<br>

<a href="https://CheckAndShip.vercel.app">
  <kbd><b>&nbsp;&nbsp;&nbsp;Open CheckAndShip.vercel.app&nbsp;&nbsp;&nbsp;</b></kbd>
</a>

<br><br>

<sub>Free in beta &nbsp;&nbsp;/&nbsp;&nbsp; Takes a few minutes &nbsp;&nbsp;/&nbsp;&nbsp; Plain English report</sub>

</div>

***

### Why we made this

You can build a full app in a weekend now. Honestly thats awesome.

Problem is, most of those tools just care about making the app run. They dont really think about locks. So everything looks fine when you test it yourself, while random people might still be able to read your users data, find a secret key in the browser, or open something they shouldnt.

Public studies already checked thousands of these apps and found plenty of open databases holding personal info. Even after owners got told about it, most still hadnt fixed it a month later. Usually not because they didnt care, they just didnt know where to start.

Most founders arent security experts. I just wanted a simple way to check my app before real users show up.

***

### What it does for you

You give us a public GitHub link or upload a zip of your project. We check it from a few different angles and tell you what looks risky in normal words.

```text
╔══════════════════╗     ╔══════════════════╗     ╔══════════════════╗     ╔══════════════════╗
║  01              ║     ║  02              ║     ║  03              ║     ║  04              ║
║  Share the code  ║ ══▶ ║  Checks run      ║ ══▶ ║  Noise removed   ║ ══▶ ║  Report & fixes  ║
╚══════════════════╝     ╚══════════════════╝     ╚══════════════════╝     ╚══════════════════╝
  GitHub or zip            keys, privacy,           only real issues         plus a recheck
                           open doors, health       with code proof          after you fix
```

Here is what gets checked, on the surface:

<table>
<tbody>
<tr>
<td width="30%"><b>01 &nbsp; Secret keys</b></td>
<td>Any passwords or private keys sitting where visitors can copy them.</td>
</tr>
<tr>
<td><b>02 &nbsp; User data privacy</b></td>
<td>Can one user peek at another persons orders, notes, or profile.</td>
</tr>
<tr>
<td><b>03 &nbsp; Open doors</b></td>
<td>Actions or pages anyone on the internet can hit without logging in.</td>
</tr>
<tr>
<td><b>04 &nbsp; Old packages</b></td>
<td>Outside libraries your app uses that already have known issues.</td>
</tr>
<tr>
<td><b>05 &nbsp; Code health</b></td>
<td>A quick look at messy spots that might bother you later.</td>
</tr>
</tbody>
</table>

A lot of checkers just dump 80 warnings on your screen and leave you stressed. We double check what we find and drop stuff we cant actually prove in your code.

When it finishes, you get a short report with the top 3 things to fix first, the exact lines to look at, and fixes ready to use. After you fix things, run a recheck so you can see it actually closed.

You can also watch it work live on screen instead of staring at a loading bar.

***

### Live test for your test copy

If you have a staging or test copy of your app, we can try acting like two normal users to see if one can reach the other persons data.

This only runs after you prove the test project is yours. It never touches your live app or real customers.

***

### About your code

Handing over your code feels weird, I get it. So the rules are simple:

* Your files stay in a temporary folder just for the check, then get deleted.
* We only read your files. We never run your app.
* Secret keys get covered up before anything else sees them.
* Nothing runs unless you say so.

***

### Good fit if

* You built something with Lovable, Bolt, v0, Replit, or Cursor and plan to launch soon.
* You are about to post on X, LinkedIn, or Product Hunt.
* A client or investor asked if the basics are locked down.
* You build solo and just want a second pair of eyes before shipping.

***

<details>
<summary><b>A few common questions</b></summary>

<br>

<b>Do I need to be technical to read the report?</b><br>
Nope. If you can build your app and read simple English, you will be fine.

<b>How much does it cost?</b><br>
Free right now while we are in beta.

<b>If my report is clean, am I 100% safe?</b><br>
Honestly no tool can promise 100%. It just means the checks we ran that day didnt find anything open. Your report also lists what was checked and what wasnt.

<b>Can I check someone elses app?</b><br>
No. Only check apps you own or have permission to test.

<b>Do I need to install anything?</b><br>
Nothing at all. Just open it in your browser.

</details>

***

<div align="center">

<p>Better to spot a problem yourself than hear about it from a stranger.</p>

<br>

<a href="https://CheckAndShip.vercel.app">
  <kbd><b>&nbsp;&nbsp;&nbsp;Try it free at CheckAndShip.vercel.app&nbsp;&nbsp;&nbsp;</b></kbd>
</a>

</div>

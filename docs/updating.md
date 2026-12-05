# Updating HooImgEdit

HooImgEdit has two parts, and they update differently.

| Part | What it is | How it updates |
|---|---|---|
| Hosted service (the MCP app) | The editor, the layer building, the tool descriptions the AI reads | Automatically. Nothing to do. If a tool list looks stale, press "Refresh tools" on the app's settings page. |
| Skill | A text file copied into your AI app when you installed it | **Not automatic.** It is a snapshot. Install it again to get a newer one. |

## Claude Code

Plugin installs are updated from the marketplace:

```
/plugin marketplace update hooimgedit
/plugin install hooimgedit@hooimgedit
```

The plugin carries the skill and the service address together, so one install is enough.

## ChatGPT desktop app

Run the same message you used to install, in a coding chat. It adds the latest skill to the plugin:

```
Install the skill from https://github.com/bakerstreethi/hooimgedit into ChatGPT.
```

Check the plugin version afterwards. If it did not change, or a second copy appeared, switch the old one off in Plugins, Skills.

## Codex

```
npx skills add bakerstreethi/hooimgedit
```

## When do I need to update the skill?

Rarely. The detailed rules live in the hosted service and update by themselves. Update the skill only when the changelog says the skill text changed (for example its trigger description).

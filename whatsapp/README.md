# Writing through WhatsApp Web

Optional. It opens each conversation with the message already written and keeps track of who you wrote
to, so nobody gets it twice. **Read [LEGAL.md](../LEGAL.md) first:** in some countries you need the
person's consent, even for a single message.

## 1. Prepare your contacts

Create `whatsapp/contacts.csv` (UTF-8) with these columns:

| Column | Content |
| --- | --- |
| `contact_id` | Any unique identifier |
| `name` | Name of the business |
| `phone_e164` | Digits only, with the country code: `442079460100` |
| `phone_type` | `mobile` or `landline` |
| `priority` | Any value you want to filter by, such as `A` |
| `digital_status` | `no_website`, `only_instagram`… |
| `message` | The text to send |

## 2. Turn it on

In the `whatsapp` section of `config/config.yaml`:

```yaml
whatsapp:
  enabled: true
  max_people_per_day: 20    # across all the runs of the day
  send_mode: manual         # you press send
```

The rest of the options are explained in that file. `send_mode: automatic` presses Enter for you on
macOS without checking the delivery. WhatsApp does not allow automated messaging and may block your
account.

## 3. Use it

```bash
gmaps-no-website whatsapp --preview   # shows the plan and opens nothing
gmaps-no-website whatsapp
```

It lists the recipients and asks you to type a confirmation before starting. It stops at the daily
limit, and you can continue another day.

The log, the pages and the state are kept in this folder. They contain personal data and git ignores
them.

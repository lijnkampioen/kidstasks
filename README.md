# Kids Chores & Credits for Home Assistant

Custom integration for:
- kids/persons
- tasks with schedules
- automatic points for done tasks
- automatic deduction for missed tasks
- redeemable rewards/items

## Install

1. Copy `custom_components/kids_chores` into your Home Assistant config directory.
2. Restart Home Assistant.
3. Add the YAML config below to `configuration.yaml`.

## Configuration example

```yaml
kids_chores:
  # Optional: set to 'on' in HA to use holiday schedule/times.
  holiday_mode_entity: input_boolean.schoolvakantie

  kids:
    - id: kid_1
      name: Janne
    - id: kid_2
      name: Mats

  tasks:
    - id: bed_opmaken
      name: Bed opmaken
      points: 3
      assignments:
        - kid_id: kid_1
          schedule:
            days: [mon, tue, wed, thu, fri]
            due_time: "07:30:00"
            weekend_due_time: "09:00:00"
            holiday_due_time: "09:30:00"
            due_time_by_day:
              wed: "08:00:00"
              fri: "08:15:00"
        - kid_id: kid_2
          schedule:
            days: [mon, tue, wed, thu, fri]
            due_time: "07:45:00"
            weekend_due_time: "09:15:00"
            holiday_due_time: "10:00:00"

    - id: gordijnen_ramen_open
      name: Gordijnen en ramen open
      points: 2
      assignments:
        - kid_id: kid_1
          schedule:
            days: [mon, tue, wed, thu, fri, sat, sun]
            due_time: "07:35:00"
            holiday_due_time: "09:00:00"
        - kid_id: kid_2
          schedule:
            days: [mon, tue, wed, thu, fri, sat, sun]
            due_time: "07:50:00"
            holiday_due_time: "09:15:00"

    - id: kattenbak_schoonmaken
      name: Kattenbak schoonmaken
      points: 4
      assignments:
        - kid_id: kid_1
          schedule:
            days: [mon, wed, fri]
            week_pattern: odd
            due_time: "18:30:00"
            holiday_due_time: "17:30:00"
        - kid_id: kid_2
          schedule:
            days: [mon, wed, fri]
            week_pattern: even
            due_time: "18:30:00"
            holiday_due_time: "17:30:00"

    - id: kamer_opruimen
      name: Kamer opruimen
      points: 5
      assignments:
        - kid_id: kid_1
          schedule:
            days: [mon, tue, wed, thu, fri]
            due_time: "19:00:00"
            weekend_due_time: "20:00:00"
        - kid_id: kid_2
          schedule:
            days: [mon, tue, wed, thu, fri]
            due_time: "19:15:00"
            weekend_due_time: "20:15:00"
            due_time_by_day:
              thu: "18:45:00"

  rewards:
    - id: ijsje
      name: IJsje halen
      cost: 12
    - id: schermtijd_30
      name: 30 minuten extra schermtijd
      cost: 18
    - id: filmavond
      name: Filmavond kiezen
      cost: 25
    - id: later_naar_bed
      name: 30 minuten later naar bed
      cost: 30
    - id: klein_speelgoed
      name: Klein speelgoed
      cost: 45
```

## What gets created

For each kid:
- `sensor.<kid_name>_chore_points`

Attributes include:
- `today_tasks` with status (`pending`, `done`, `missed`)
- totals for completed/missed tasks and redeemed rewards

## Services

- `kids_chores.complete_task`
- `kids_chores.mark_task_not_done`
- `kids_chores.redeem_reward`
- `kids_chores.reset_day`

Examples:

```yaml
service: kids_chores.complete_task
data:
  kid_id: kid_1
  task_id: bed_opmaken
```

```yaml
service: kids_chores.redeem_reward
data:
  kid_id: kid_1
  reward_id: ijsje
```

## Points logic

- Done task before/at due-time check: points are added.
- If task is still pending after due time: points are deducted automatically.
- Each task can only be scored once per day.

## Schedule options

- `assignments` lets you define separate schedules per child per task.
- `due_time_by_day` overrides time for specific weekdays (`mon`..`sun`).
- `weekend_due_time` sets an alternate time for `sat` and `sun`.
- `holiday_due_time` is used when `holiday_mode_entity` is `on`.
- `holiday_days` can optionally define active days during holidays.
- `week_pattern` can be `all`, `odd`, or `even` for alternating weeks.

## Daily alternation example (instead of week_pattern)

Use this pattern when you want the kids to rotate every day:

```yaml
kids_chores:
  tasks:
    - id: kattenbak_schoonmaken
      name: Kattenbak schoonmaken
      points: 4
      assignments:
        - kid_id: kid_1 # Janne
          schedule:
            days: [mon, wed, fri, sun]
            due_time: "18:30:00"
        - kid_id: kid_2 # Mats
          schedule:
            days: [tue, thu, sat]
            due_time: "18:30:00"
```

## Rotation choice guide

- Choose `week_pattern` (`odd`/`even`) if you want predictable full-week ownership.
- Choose daily alternation (`days` split between kids) if you want equal spread within each week.
- Keep both kids on the same `due_time` when fairness is more important than flexibility.
- Use `holiday_due_time` to avoid penalties during vacation mornings or family trips.

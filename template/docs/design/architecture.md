# Architecture

_Last updated: {{DATE}}_

{{PROJECT}} is … (what it is and who it's for, in two or three sentences).

## Areas

Each area has its own page: the rules it keeps today, its components, the data it keeps and its decision records, which are also under the same name in the [index](README.md). This page keeps what crosses the areas: the parts, how they connect, and how data moves between them.

| Area | What's in it |
|---|---|
{{AREA_ROWS}}

## Components

A diagram of the parts and what connects them. A code block of boxes and labelled arrows is enough:

```
 people ──▶ app ──▶ database
             │
             └──▶ an outside service (what it's called for)
```

## Data flow

1. **The first flow.** How data gets in, where it's stored, and who reads it, linking the records behind each step.

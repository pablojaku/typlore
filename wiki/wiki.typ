#import "../src/typlore.typ": *   // typlore's src/, relative to this file
#let cfg = toml("typlore.toml")
#show: wiki.with(name: cfg.name, repo-url: cfg.at("repo_url", default: none))
#index-page(title: cfg.name + " wiki", intro: [How typlore turns a project's git repository into a layered wiki whose every source is checked: what it is for, how to use it, and how its parts work.])
// One #include per page, in layer order:

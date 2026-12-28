// Run with: npm test   (Node's built-in test runner, no extra packages)
import assert from "node:assert/strict";
import { test } from "node:test";

import { buildSkillIndex } from "../src/lib/skills.js";

const skill = (name, { level = 3, featured = false } = {}) => ({ name, level, is_featured: featured });

const DATA = {
  experience: [
    { role: "Backend Developer", company: "Shopno", skills: ["Python", "Django"] },
    { role: "Sales Assistant", company: "Nisa", skills: [] },
  ],
  projects: [
    { title: "Crypto Stream Analytics", slug: "crypto-stream-analytics", skills: ["Python", "Kafka"] },
    { title: "Shopverse", slug: "shopverse", skills: ["Django", "Python"] },
  ],
  skill_categories: [
    { name: "Languages", slug: "languages", skills: [skill("Python"), skill("Go")] },
    { name: "Frameworks", slug: "frameworks", skills: [skill("Django", { featured: true })] },
    { name: "Streaming", slug: "streaming", skills: [skill("Kafka", { featured: true })] },
    { name: "Empty", slug: "empty", skills: [] },
  ],
};

test("each skill lists the roles and projects that use it, with links", () => {
  const { categories } = buildSkillIndex(DATA);
  const python = categories[0].skills.find((s) => s.name === "Python");

  assert.deepEqual(python.uses, [
    { kind: "role", label: "Backend Developer, Shopno", href: "/experience" },
    { kind: "project", label: "Crypto Stream Analytics", href: "/projects/crypto-stream-analytics" },
    { kind: "project", label: "Shopverse", href: "/projects/shopverse" },
  ]);
  assert.equal(python.category, "Languages");
});

test("skills nobody used are kept but have no evidence, and empty areas are dropped", () => {
  const index = buildSkillIndex(DATA);

  assert.deepEqual(index.categories.map((c) => c.slug), ["languages", "frameworks", "streaming"]);
  assert.deepEqual(index.categories[0].skills.find((s) => s.name === "Go").uses, []);
  assert.equal(index.totalSkills, 4);
  assert.equal(index.usedSkills, 3);
});

test("the ranking puts most evidence first, then featured skills, then A to Z", () => {
  const data = {
    ...DATA,
    projects: [...DATA.projects, { title: "HRMS", slug: "hrms", skills: ["Kafka"] }],
    skill_categories: [
      ...DATA.skill_categories,
      { name: "Data", slug: "data", skills: [skill("Hadoop"), skill("Airflow")] },
    ],
    experience: [...DATA.experience, { role: "Intern", company: "Lab", skills: ["Hadoop", "Airflow"] }],
  };

  const ranked = buildSkillIndex(data).ranked.map((s) => `${s.name}:${s.uses.length}`);
  // Python 3; Django and Kafka 2 each (both featured, so A to Z); Airflow and Hadoop 1 each (A to Z).
  assert.deepEqual(ranked, ["Python:3", "Django:2", "Kafka:2", "Airflow:1", "Hadoop:1"]);
});

test("a featured skill wins a tie on evidence", () => {
  const data = {
    experience: [],
    projects: [{ title: "P", slug: "p", skills: ["Alpha", "Beta"] }],
    skill_categories: [{ name: "X", slug: "x", skills: [skill("Alpha"), skill("Beta", { featured: true })] }],
  };
  assert.deepEqual(buildSkillIndex(data).ranked.map((s) => s.name), ["Beta", "Alpha"]);
});

test("a skill named by a role or project but missing from every area is ignored", () => {
  const data = { ...DATA, projects: [{ title: "P", slug: "p", skills: ["Rust"] }] };
  const index = buildSkillIndex(data);
  assert.ok(!index.ranked.some((s) => s.name === "Rust"));
});

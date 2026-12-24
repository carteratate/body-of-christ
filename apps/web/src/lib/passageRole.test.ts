import { describe, expect, it } from "vitest";

import { displayRole, opensWithRole, rejectedLabel, voiceCaption, voiceCopyLabel, voiceSays } from "./passageRole";

describe("displayRole", () => {
  it("names a Summa objection, which reads as a flat assertion without it", () => {
    // Ingest moves "Objection N" out of `content` into `unit_label`, so the passage
    // itself gives the reader nothing: "It would seem that fear causes involuntariness
    // simply..." attributed to Aquinas, cited to the Summa.
    expect(displayRole("summa", "Objection 4", "ST II-II, Q. 110, Art. 3")).toBe("Objection 4");
    expect(displayRole("summa", "Reply to Objection 4", "ST II-II, Q. 110, Art. 3"))
      .toBe("Reply to Objection 4");
  });

  it("stays silent for collections whose label is a locator, not an argument role", () => {
    // "Can. 1055 §1" names where a passage sits, not whose position it states. Printing
    // it beside a citation that already locates the passage is noise.
    expect(displayRole("canon-law", "Can. 1055 §1", "Code of Canon Law")).toBeNull();
    expect(displayRole("bible", "1", "John 1:1")).toBeNull();
    expect(displayRole("catechism", "§17", "CCC 17")).toBeNull();
    expect(displayRole("church-fathers", "Chapter 3", "Confessions III")).toBeNull();
  });

  it("stays silent when there is no role at all", () => {
    expect(displayRole("summa", null, "ST I, Q. 1")).toBeNull();
    expect(displayRole("summa", undefined, "ST I, Q. 1")).toBeNull();
    expect(displayRole("summa", "   ", "ST I, Q. 1")).toBeNull();
  });

  it("does not repeat a role the citation already carries", () => {
    // Inert against today's corpus — 0 of 26,748 labelled Summa chunks have their
    // unit_label inside their reference — so this pins the guard's behaviour rather
    // than a case that occurs.
    expect(displayRole("summa", "Objection 4", "ST II-II, Q. 110, Art. 3, Objection 4"))
      .toBeNull();
  });

  it("handles a missing citation without suppressing the role", () => {
    expect(displayRole("summa", "Objection 4", null)).toBe("Objection 4");
  });
});

describe("rejectedLabel", () => {
  it("is the unit label of a rejected passage", () => {
    expect(rejectedLabel({ voice: "rejected", unit_label: " Condemned proposition 10 " }))
      .toBe("Condemned proposition 10");
  });

  it("still marks a rejected passage that has no label", () => {
    expect(rejectedLabel({ voice: "rejected", unit_label: null })).toBe("Rejected position");
  });

  it("is null for any other passage", () => {
    expect(rejectedLabel({ unit_label: "Objection 1" })).toBeNull();
    expect(rejectedLabel({ voice: null, unit_label: "Objection 1" })).toBeNull();
    expect(rejectedLabel({ voice: "affirmed", unit_label: "Objection 1" })).toBeNull();
  });
});

describe("opensWithRole", () => {
  it("is true when the passage's own first words are its role", () => {
    // 3,122 of 3,260 Summa answers open "I answer that, ..." and 3,044 of 3,050 "On the
    // contrary, ..." (live corpus, 20 Nov 2026): a caption above them reads as a repeat.
    expect(opensWithRole("I answer that, This sacrament was appropriately instituted", "I answer that")).toBe(true);
    expect(opensWithRole("  On the contrary, It is written", "On the contrary")).toBe(true);
    expect(opensWithRole("on the contrary, it is written", "On the contrary")).toBe(true);
  });

  it("is false when the text does not say it: a continued answer, a second sed contra, an objection", () => {
    expect(opensWithRole("A falling short of the just due may be considered", "I answer that")).toBe(false);
    expect(opensWithRole("Further, if the soul as soon as separated gained knowledge", "On the contrary")).toBe(false);
    expect(opensWithRole("It would seem that the marriage act is not meritorious", "Objection 1")).toBe(false);
  });

  it("needs the whole role, not a word that begins with it", () => {
    expect(opensWithRole("I answer thatched roofs", "I answer that")).toBe(false);
  });
});

describe("voiceCaption", () => {
  it("captions both voices and nothing else", () => {
    expect(voiceCaption({ voice: "rejected", unit_label: "Objection 1" }))
      .toEqual({ voice: "rejected", label: "Objection 1" });
    expect(voiceCaption({ voice: "condemned", unit_label: " Letter of Arius to Eusebius of Nicomedia " }))
      .toEqual({ voice: "condemned", label: "Letter of Arius to Eusebius of Nicomedia" });
    expect(voiceCaption({ voice: "condemned", unit_label: null }))
      .toEqual({ voice: "condemned", label: "Document by a condemned writer" });
    expect(voiceCaption({ voice: null, unit_label: "Objection 1" })).toBeNull();
    expect(voiceCaption({ voice: "heretic", unit_label: "x" })).toBeNull();
  });
});

describe("voiceCopyLabel", () => {
  it("keeps a rejected position's label alone", () => {
    expect(voiceCopyLabel({ voice: "rejected", label: "Objection 1" }, "Thomas Aquinas")).toBe("Objection 1");
  });

  it("adds the caption's words to a condemned writer's document (Carter, 10 Dec 2026)", () => {
    const caption = { voice: "condemned" as const, label: "Letter of Arius to Eusebius of Nicomedia" };
    expect(voiceCopyLabel(caption, "Sozomen")).toBe(
      "Letter of Arius to Eusebius of Nicomedia · by a writer the Church condemned; recorded by Sozomen");
    expect(voiceSays(caption, " ")).toBe("by a writer the Church condemned");
  });

  it("is null for a passage in neither voice", () => {
    expect(voiceCopyLabel(null, "Sozomen")).toBeNull();
  });
});

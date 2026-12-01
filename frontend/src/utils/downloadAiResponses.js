import {
  Document,
  HeadingLevel,
  Paragraph,
  Packer,
  Table,
  TableCell,
  TableRow,
  WidthType,
} from "docx";

const heading = (text, level = HeadingLevel.HEADING_1) => (
  new Paragraph({ text, heading: level })
);

const paragraph = (text) => new Paragraph({ text: text || "—" });

function comparisonTable(changes) {
  const rows = [
    ["Element", "Location", "Description", "File"],
    ...changes.map(({ element, location, description, file_path }) => [
      element,
      location,
      description,
      file_path,
    ]),
  ];

  return new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    rows: rows.map((cells) => new TableRow({
      children: cells.map((text) => new TableCell({
        children: [paragraph(text)],
      })),
    })),
  });
}

function groupingParagraphs(groups) {
  return groups.flatMap((group) => {
    const members = group.members.map((member) => (
      `${member.sha.slice(0, 7)} — ${member.message || "No commit message"}`
    ));
    const files = [...new Set(group.members.flatMap((member) => member.website_files))];

    return [
      heading(group.title, HeadingLevel.HEADING_2),
      paragraph(group.explanation),
      paragraph(`Likely UI milestone: ${group.likely_ui_milestone ? "Yes" : "No"}`),
      ...(group.visual_significance
        ? [paragraph(`Visual significance: ${group.visual_significance}`)]
        : []),
      heading("Member commits", HeadingLevel.HEADING_3),
      ...members.map(paragraph),
      ...(files.length > 0
        ? [
          heading("Changed website files", HeadingLevel.HEADING_3),
          ...files.map(paragraph),
        ]
        : []),
    ];
  });
}

export async function createAiResultDocx({ type, grouping, comparison, pair, pagePath }) {
  const isComparison = type === "comparison";
  const children = [
    heading("Git Gallery AI Result", HeadingLevel.TITLE),
    paragraph(`Generated: ${new Date().toLocaleString()}`),
  ];

  if (isComparison) {
    children.push(
      heading("Screenshot comparison"),
      paragraph(`Commits: ${pair.map((commit) => commit.sha.slice(0, 7)).join(" → ")}`),
      ...(pagePath ? [paragraph(`Page: ${pagePath}`)] : []),
    );

    if (comparison.result.changes.length > 0) {
      children.push(comparisonTable(comparison.result.changes));
    } else {
      children.push(paragraph("No visible changes were reported."));
    }

    if (comparison.result.limitations.length > 0) {
      children.push(
        heading("Limitations", HeadingLevel.HEADING_2),
        ...comparison.result.limitations.map(paragraph),
      );
    }
  } else {
    children.push(heading("AI commit groups"));
    children.push(...groupingParagraphs(grouping.groups));
  }

  const document = new Document({
    sections: [{ children }],
  });

  return Packer.toBlob(document);
}

export async function downloadAiResult(options) {
  const blob = await createAiResultDocx(options);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = options.type === "comparison"
    ? "git-gallery-screenshot-comparison.docx"
    : "git-gallery-commit-groups.docx";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

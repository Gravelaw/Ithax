/**
 * Calculators (`#/calculators`, issue 783; spec 5 "Service and MCP", Calculators): each formula
 * the service lists, by its domain. A calculator opens filled in from its published worked
 * example, answers on the service, and shows the source of its formula. Nothing is stored: what
 * was typed is kept while the screen is open.
 */
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { ApiClient, ApiResult } from "../api/client";
import type {
  Calculated,
  CalculatedTable,
  Calculator,
  CalculatorCitation,
  Issue,
} from "../api/types";
import { Chart } from "../charts/Chart";
import { type RowLight, useRowLight } from "../charts/RowLight";
import { IssueList, ServiceProblem } from "../components/ServiceProblem";
import { usePendingRequest } from "../components/usePendingRequest";
import { controlChart } from "./controlChart";
import { cellText, domainWords, type Fields, fieldsOf, headed, inputsOf, placeOf } from "./draft";
import { FillFromFile } from "./FillFromFile";
import { FieldList, IssuesAt } from "./fields";
import "../canvas/screens.css";
import "./calculators.css";

/** The form and the last answer to it, by calculator. */
interface Work {
  fields: Fields;
  result: ApiResult<Calculated> | null;
}

const opened = (calculator: Calculator): Work => ({
  fields: fieldsOf(calculator.inputs, calculator.example),
  result: null,
});

export function CalculatorsScreen({ client }: { client: ApiClient }) {
  const [listed, setListed] = useState<ApiResult<Calculator[]> | null>(null);
  const [kind, setKind] = useState<string | null>(null);
  const [work, setWork] = useState<Record<string, Work>>({});

  useEffect(() => {
    let open = true;
    void client.listCalculators().then((result) => {
      if (!open) return;
      setListed(result);
      if (result.kind === "ok") {
        setWork(Object.fromEntries(result.data.map((item) => [item.kind, opened(item)])));
      }
    });
    return () => {
      open = false;
    };
  }, [client]);

  const calculators = listed?.kind === "ok" ? listed.data : [];
  const chosen = calculators.find((item) => item.kind === kind) ?? calculators[0];
  const chosenWork = chosen === undefined ? undefined : work[chosen.kind];
  const domains = [...new Set(calculators.map((item) => item.domain))];
  return (
    <section className="calculators-screen" aria-labelledby="screen-heading">
      <h1 id="screen-heading" className="title">
        Calculators
      </h1>
      <ServiceProblem result={listed} />
      {chosen === undefined || chosenWork === undefined ? null : (
        <>
          <nav className="calculator-list" aria-label="Calculators">
            {domains.map((domain) => (
              <div key={domain}>
                <h2 className="subheading">{domainWords(domain)}</h2>
                <ul>
                  {calculators
                    .filter((item) => item.domain === domain)
                    .map((item) => (
                      <li key={item.kind}>
                        <button
                          type="button"
                          className="list-item"
                          aria-current={item === chosen ? "true" : undefined}
                          onClick={() => setKind(item.kind)}
                        >
                          {item.title}
                        </button>
                      </li>
                    ))}
                </ul>
              </div>
            ))}
          </nav>
          <CalculatorForm
            key={chosen.kind}
            client={client}
            calculator={chosen}
            work={chosenWork}
            onWork={(next) => setWork((now) => ({ ...now, [chosen.kind]: next }))}
          />
        </>
      )}
    </section>
  );
}

function issuesByPlace(calculator: Calculator, work: Work): Map<string, Issue[]> {
  const places = new Map<string, Issue[]>();
  const issues = work.result?.kind === "ok" ? work.result.data.issues : [];
  for (const issue of issues) {
    const place = placeOf(calculator.inputs, work.fields, issue.path);
    places.set(place, [...(places.get(place) ?? []), issue]);
  }
  return places;
}

function CalculatorForm({
  client,
  calculator,
  work,
  onWork,
}: {
  client: ApiClient;
  calculator: Calculator;
  work: Work;
  onWork: (work: Work) => void;
}) {
  const { busy, run } = usePendingRequest();
  const heading = useId();
  // The fields shown now: an answer to earlier ones is not shown beside them.
  const shown = useRef(work.fields);
  shown.current = work.fields;
  const places = useMemo(() => issuesByPlace(calculator, work), [calculator, work]);
  const general = places.get("/inputs") ?? [];
  const beside = [...places].filter(([place]) => place !== "/inputs").length;
  const edit = (fields: Fields) => onWork({ fields, result: null });

  const calculate = () => {
    const asked = work.fields;
    void run(
      () => client.calculate(calculator.kind, inputsOf(calculator.inputs, asked)),
      (result) => {
        if (shown.current === asked) onWork({ fields: asked, result });
      },
    );
  };

  const { result } = work;
  return (
    <div className="calculator">
      <h2 id={heading} className="heading">
        {calculator.title}
      </h2>
      <p>{calculator.summary}</p>
      <form
        aria-labelledby={heading}
        onSubmit={(event) => {
          event.preventDefault();
          calculate();
        }}
      >
        <FillFromFile client={client} calculator={calculator} fields={work.fields} onFill={edit} />
        <IssuesAt value={places}>
          <FieldList
            schema={calculator.inputs}
            fields={work.fields}
            path="/inputs"
            onChange={edit}
          />
        </IssuesAt>
        <div className="button-row calculator-buttons">
          <button type="submit" className="primary" aria-disabled={busy || undefined}>
            {busy ? "Calculating…" : "Calculate"}
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => edit(fieldsOf(calculator.inputs, calculator.example))}
          >
            Use the worked example
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => edit(fieldsOf(calculator.inputs, {}))}
          >
            Clear
          </button>
        </div>
      </form>
      <ServiceProblem result={result} />
      <div role="alert">
        {general.length > 0 ? (
          <IssueList issues={general.map((issue) => ({ ...issue, path: "" }))} />
        ) : null}
        {beside > 0 ? (
          <p>
            {beside === 1
              ? "One place in the form needs a change; it is marked there."
              : `${beside} places in the form need a change; each is marked there.`}
          </p>
        ) : null}
      </div>
      <div role="status">
        {result?.kind === "ok" && result.data.answer !== null ? (
          <Answer title={calculator.title} answer={result.data.answer} />
        ) : null}
      </div>
      <Source citation={calculator.citation} />
    </div>
  );
}

function Answer({ title, answer }: { title: string; answer: NonNullable<Calculated["answer"]> }) {
  return (
    <section className="calculator-answer" aria-label="Answer">
      <h3 className="subheading">Answer</h3>
      {answer.values.length === 0 ? null : (
        <table className="data-table">
          <caption className="visually-hidden">{title}</caption>
          <tbody>
            {answer.values.map((item) => (
              <tr key={item.name}>
                <th scope="row">{headed(item.title, item.unit)}</th>
                <td>{cellText(item.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {answer.tables.map((table) =>
        table.chart === "control" ? (
          <ChartedTable key={table.name} table={table} />
        ) : (
          <AnswerTable key={table.name} table={table} />
        ),
      )}
      {answer.not_shown.length === 0 ? null : (
        <>
          <h4 id="not-shown" className="subheading">
            What this does not show
          </h4>
          <ul aria-labelledby="not-shown">
            {answer.not_shown.map((sentence) => (
              <li key={sentence}>{sentence}</li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

/** A table and its chart: the row pointed at in one is lit in the other. */
function ChartedTable({ table }: { table: CalculatedTable }) {
  const light = useRowLight();
  const draw = useMemo(() => controlChart(table), [table]);
  return (
    <>
      <div className="calculator-chart">
        <Chart
          draw={draw}
          light={light}
          label={`${table.title}, drawn; the table has its numbers`}
        />
      </div>
      <AnswerTable table={table} light={light} />
    </>
  );
}

function AnswerTable({ table, light }: { table: CalculatedTable; light?: RowLight }) {
  return (
    // A wide table scrolls by the arrow keys too (WCAG 2.1.1).
    // biome-ignore lint/a11y/noNoninteractiveTabindex: a region that scrolls takes the focus.
    <section className="table-wrap" tabIndex={0} aria-label={table.title}>
      <table className="data-table">
        <caption>{table.title}</caption>
        <thead>
          <tr>
            {table.columns.map((column) => (
              <th key={column.name} scope="col">
                {headed(column.title, column.unit)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody {...light?.body}>
          {table.rows.map((row, at) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: an answer's rows never move.
            <tr key={at} data-row={at}>
              {row.map((cell, column) => (
                <td key={table.columns[column]?.name}>{cellText(cell)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Source({ citation }: { citation: CalculatorCitation }) {
  return (
    <section className="calculator-source" aria-label="Source">
      <h3 className="subheading">Source</h3>
      <p>Formula: {citation.formula}</p>
      <p>Worked example: {citation.example}</p>
      {citation.url === null ? null : (
        <p>
          <a href={citation.url} target="_blank" rel="noopener noreferrer">
            {citation.url} (opens your browser)
          </a>
        </p>
      )}
    </section>
  );
}

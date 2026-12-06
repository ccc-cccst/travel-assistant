"""Group appendix material by subject and simplify its headings."""
import re

def organize_appendices(text):
    head, tail = text.split('\\appendix', 1)
    tail = tail.replace('\\end{document}', '')
    matches = list(re.finditer(r'\\section\{([^}]+)\}', tail))
    sections = {}
    for i, match in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(tail)
        body = tail[match.end():end].strip()
        body = re.sub(r'(?:\s*\\clearpage\s*)+$', '', body).strip()
        sections[match.group(1)] = body
    def take(name):
        return sections.pop(name)
    def section(title, body):
        return '\\section{' + title + '}\n' + body

    implementation = section('Implementation Details',
        '\\label{app:implementation}\n\\subsection{Code Structure}\n' + take('Implementation and Evidence Map') +
        '\n\n\\subsection{Selection Rules}\n' + take('Selection Thresholds'))

    protocol = take('Repeated-Experiment Records and Remaining Evaluation')
    protocol = protocol.replace('\\paragraph{Data and controls.}', '\\subsection{Data and Experimental Controls}')
    protocol = protocol.replace('\\paragraph{Measurement.}', '\\subsection{Metrics and Resource Limits}')
    protocol = protocol.replace('\\paragraph{Failures and quality interpretation.}', '\\subsection{Failure Analysis}')
    protocol = protocol.replace('\\paragraph{Reproduction and checks.}', '\\subsection{Experiment Records}')
    protocol = protocol.replace('\\paragraph{Remaining evaluation.}', '\\subsection{Further Evaluation}')
    records_start = protocol.index('\\subsection{Experiment Records}')
    further_start = protocol.index('\\subsection{Further Evaluation}')
    records = protocol[records_start:further_start].strip()
    further = protocol[further_start:].strip()
    protocol = protocol[:records_start].strip()
    tables = take('Detailed Tables for the Main Experiments')
    tables = tables.replace('\\label{app:experiment-tables}', '\\subsection{Detailed Results}\n\\label{app:experiment-tables}')
    experiments = section('Experimental Details', protocol + '\n\n' + tables + '\n\n' + further)

    additional = take('Earlier Presentation Experiments')
    replacements = {
        'Experimental Setup and Evaluation Metrics': 'Setup and Metrics',
        'Overall System Performance': 'System Comparison',
        'Planning Efficiency of Batch Proposals': 'Batch Planning Efficiency',
        'Itinerary Quality and Travel Trade-offs': 'Itinerary Quality',
        'Model-Backend Comparison': 'Cloud and Local Models',
    }
    for old,new in replacements.items():additional=additional.replace('\\subsection{'+old+'}', '\\subsection{'+new+'}')
    additional = section('Additional Experiments', additional + '\n\n\\subsection{Data Sources}\n' + take('Presentation Experiment Sources'))

    search = take('Supplementary Search-Budget Comparison')
    for old,new in {
        'Paired Records and Evaluation Questions': 'Setup',
        'Candidate and Layout Coverage': 'Candidate Coverage',
        'Completion and First-Result Latency': 'Planning Latency',
        'Recommendation Stability and Trade-offs': 'Recommendation Changes',
        'Connecting Search Outcomes to Delivered Choices': 'Summary',
    }.items():search=search.replace('\\subsection{'+old+'}', '\\subsection{'+new+'}')
    search = section('Search-Budget Analysis', search + '\n\n\\subsection{Per-Case Results}\n' + take('Exact Paired Records'))

    reproduction = take('Reproduction and Test Status').replace('\\subsection{Observed test outcomes}', '\\subsection{Software Tests}')
    reproduction = reproduction.replace('Compile \\path{ShortTrip_Final_Report.tex}', '\\subsection{Building the Report}\nCompile \\path{ShortTrip_Final_Report.tex}')
    # Keep commands and missing test fixtures together with the software tests.
    start = reproduction.index('\\subsection{Building the Report}')
    commands = reproduction.index('The two targeted checks were run')
    build = reproduction[start:commands].strip()
    reproduction = reproduction[:start] + reproduction[commands:] + '\n\n' + build
    reproduction = reproduction.replace('\\label{app:reproduction}', '')
    reproduction = section('Reproducibility', '\\label{app:reproduction}\n' + records + '\n\n' + reproduction)
    engineering = section('Project Implementation', take('Engineering Scope and Course Deliverables'))
    disclosure = section('Contributions and AI Use', take('Team Contributions and AI Usage'))
    assert not sections, sections.keys()
    result = head + '\\appendix\n' + '\n\n\\clearpage\n'.join([
        implementation, experiments, additional, search, reproduction, engineering, disclosure
    ]) + '\n\\end{document}\n'
    # Merged appendix items are now subsections, so use section references for their labels.
    for label in ['app:thresholds','app:presentation','app:records','app:experiment-tables']:
        result=result.replace('Appendix~\\ref{'+label+'}', 'Section~\\ref{'+label+'}')
    return result

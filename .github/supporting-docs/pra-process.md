# Introduction and How-To: New Work Product Risk Analysis

## Management Summary
- The CAEO procedure on Quality Assurance requires the CITO squads to be able to show factual proof, that for every feature
and change the inherent risk was considered, and if material, also is documented in the Product Risk Analysis (PRA)
- PRA is documented in the work item ‘risk’ and enables squads to identify and register product risks, link them to delivery work
(feature or PBI), and drive appropriate quality measures and delivery decisions.
By 31-12-2026, this information will form the foundation of our reporting to the regulator
- All DevOps squads working in Azure DevOps projects are required to assess the risk during refinement, and document it
respectively. More than 420 Azure DevOps projects are monitored; the KPI is # of PBIs without a PRA, where a PRA is needed
<= 10%, from 01.10.2026 onwards
- To roll out this CITO-wide implementation, it will be presented to the CPPG on 27th August. The CTOs are asked for their
additional support in pushing this to their squads via the Tech Domain leads and their (senior) Tech Leads and Area Leads, as
well as to their Azure DevOps Project Administrators
- For questions on the content and the ‘why’ behind quality engineering, please reach out to the colleagues at CAEO, Linda
Sprang-Vogel
- For questions on the technical feasibility, or if the squads are experiencing technical difficulties, please raise a ticket to squads
Scullers

## Introduction to PRA

**What is a Product Risk Analysis (PRA)?**
A product risk is the identified chance that the product will fail in relation to the expected damage if it does
fail. The PRA itself is the session that will identify those.

**Product risk is not Project Risk**
The project risks are those risks which affect the project outcomes (on time,
on budget, with acceptable performance). Product risks include those risks associated with the use of the
product.

**Why do we execute a PRA?**
A PRA determines the focus of the test activities, and provides guidance on the scope of testing and other
quality measures. When there is a high risk, more effort will be put in testing, when there is a low risk, they
will spend less effort. These risks also are input for the level of production monitoring.

## Introduction to PRA: Context
**Why now?**

The Product Risk Analysis (PRA) as part of risk based testing, and documented in the Azure DevOps work item ‘risk’, which links to
Features or Product Backlog Item (PBI). By introducing this item in every Azure Project we can report on the link between PBI and
PRA.
By 31.12.2026, this information is the foundation of our reporting towards the regulator.

The content, format and knowledge of the PRA is heavily based on the efforts put forward by the QA Guild from RNLT (thank
you!), meaning we are aligned with the ongoing work here and make it available for all squads within CITO. We were also able to
set up the generic structure in all 400+ Azure projects already, to reduce the workload on the individual squads. The reporting will
be based on the link between a PBI or Feature and PRA.

Automation, evidence traceability and release controls will be introduced gradually as the process matures. Together with a
behavioral change for true risk-based testing, this will be in scope for 2027 and beyond.

## Product Risk Working
**Understanding the purpose and value of Product Risk Analysis and Risk Based Testing**

### What
A Product Risk Analysis (PRA) helps the squad identify what
could go wrong in the solution and what impact that would
have on customers, business processes, data and the bank.
- Focus on product risks, not project risks.
- Use Quality Characteristics to identify risks.
- Helps determine appropriate test coverage, test effort and
quality measures based on identified product risks.
- Support risk-based testing by focusing effort where it
matters most.
- Perform during refinement and updated when needed.

### Why
**For Squads:**
- Focus testing on the highest risks.
- Identify risks before development and testing start.
- Look beyond happy-flow scenarios.
- Improve discussions during refinement.
- Make informed decisions on test coverage and
automation.
**For Rabobank:**
- Support mandatory Risk Based Testing standards.
- Provide evidence that quality decisions were made
consciously.
- Help to demonstrate compliance with internal standards
and audit expectations

**Every squad performs a Product Risk Analysis**
The PRA helps us focus on what matters most, while ensuring we work consistently and in line with Rabobank quality standards.

## Risk Based Testing Adoption Path
**How squads evolve in applying Product Risk Analysis and Risk Based Testing**

**The Product Risk Analysis is the same for every squad.**
- The stages below illustrate how Product Risk Analysis and Risk Based Testing can be
progressively embedded into the squad's way of working.
- They show how identified product risks are progressively used to determine test coverage,
test effort and quality decisions.

| Stages | Risk Based Testing |
| --- | --- |
| Beginner | Risks are mitigated, but inconsistently. Risk mitigation may occur once per release. |
| Intermediate | Formal, repeatable risk mitigation process. |
| Advanced | RBT integrated into the full SDLC; automation strategy is risk driven. Continuous updating of risk exposure during sprints |
| Expert | Continuous, predictive, automated risk driven mitigation by the extensive use of quality measures. |

## Risk Based Testing Process
**Use identified product risks to determine the appropriate test coverage, test intensity and quality measures.**

**Backwards and forwards Traceability**
- Identify risks: Identify Risks for the specific work item.
- Use quality characteristics: Use the quality characteristics to identify the product risk.
- Set risk level: Set level of the product risk together with the squad.
- Set test level and define measures: Based on the prio and quality characteristic, you can derive the test technique.
- Prepare test cases: Prepare the test cases in the given test level with the given technique, also decide whether automation is needed.
- Execute test cases: Execute and document tests.

## Way of Working
**Select the work items that are in scope and identify risks at the appropriate level.**

**Input for the PRA**
• Sprint Backlog
• Epic
• Feature
• PBI
**Risks can be identified on:**
• Feature level
• PBI level

Identify the risk at the level where the business impact becomes visible. The goal is not to analyse every work item. The goal is to identify the product risks that matter most. Not every work item requires the same level of testing. Product risks help determine where additional test effort is justified.

## Refinement: Explore Product Risks
**Use refinement to understand the work item and identify product risks together as a squad**

Refinement is the preferred moment to perform a Product Risk Analysis. By discussing the work item and exploring potential
product risks together, the squad creates a shared understanding of what matters most and what requires additional testing
effort.

**Steps:**
1. Understand the work item
    - Scope.
    - Business value.
    - Acceptance criteria.
2. Explore product risk
    - Use quality characteristics.
    - Use product risk exploration guide.
    - Discuss impact and potential failures.
3. Document risks
    - Capture identified product risks
    - Link risks to the work item
    - Document identified risk and impact

## Very concretely: How to for the squads
**Two steps are expected for every PBI & Feature during the refinement ritual**

### Step 1: Determine if there is product risk related to the PBI or Feature 

Per Feature and PBI, the custom field “PRA Needed” is
introduced, with the 2 options of “Yes” or “No”.
If no, the documentation is sufficient, and risk consideration
for the work item is fine.
If yes, proceed with step 2, to link and fill out the Product
Risk Analysis

Display name: PRA Needed
Reference name: Custom.PRANeeded
Data type: Picklist(String)
Allowed values: "Yes", "No"

### Step 2: If yes, link the work item ‘Risk’ to the PBI or Feature as ‘related to’ and fill it out

Create a new risk work item and link it as related to the PBI you are refining.

## Reporting on progress

Azure DevOps will become the primary system of record, and the reporting functionality of PowerBI will be used to measure
progress. The matured ambition is to have this reporting also in Nexa Insights, but it won’t be feasible on the short-term.

To be able to deliver central regular reporting on PRA data, we need the same standardized technical foundation with consistent
meta data across AzDo projects/processes in Raboweb. This means consistent usage of custom fields (reference names of the
fields, controlled list of same allowed values, the same workflow/states of the new custom work item type; Risk) across all AzDo
projects/processes in Raboweb. All integrations, reports, Analytics views, REST API calls, Power Automate flows and future
automations must be built on the same/consistent meta-data foundation.

Progress will be reported per Azure DevOps Project linked to a Tribe/ Tech Domain. Currently there are more than 420 projects
identified.

## Solution PRA registration in Azure DevOps

**Purpose of the solution**
- Enable auditable Product Risk Analysis registration within Azure DevOps through a standardized work item model.
- Provide a standardized technical foundation with standard reference fields to ensure consistency for efficient traceability
- Enable enterprise-wide central reporting on the Product Risk Analysis

**Overview of the solution**
1. Create a solution to be used in a standard way to track PRA in raboweb test env.
    A. Create a custom field: PRA needed in originating work items (WITS)
        **Feature**
        Existing default work item type in AzDo Add custom field "PRA Needed":
        - Reference name: Custom.PRANeeded
        - Data Type: Controlled picklist /String
        - Allowed values: Yes, No
        **PBI**
        Existing default work item type in AzDo Add custom field "PRA Needed":
        - Reference name: Custom.PRANeeded
        - Data Type: Controlled picklist /String
        - Allowed values: Yes, No
    
    B. Create NEW Work item type, 'Risk' to "relate to" originating WIT
        **Risk**
        New work item type

        New Lifecycle/states for the work item type

        Standard system & custom fields for the WIT:
        - System.CreatedDate
        - System.CreatedBy
        - Microsoft. VSTS.Common.ClosedDate Microsoft. VSTS.Common.ClosedBy
        - Custom.RiskRating
        - Custom.MitigatedReason

2. Support on configuration of target AzDo Processes.
    **Information package**
    Deliver information package for self configuration for process/project owners of projects to ensure consistency
    **Implement the solution in T4E Tribe AzDo Project**
    Pilot implementation in Tech4Engineering AzDo Project
    **Investigate automation**
    Investigate the feasibility of the roll out with automation across all target processes

3. Monitor PRA data across AzDo Projects
    **Deliver regular reporting on PRA in AzDo Projects for audit**

    Metrics to be defined

    Example metrics:
    - Percentage of PBIs linked to a PRA
    - Percentage of Features linked to a PRA
    - Count of unique PRA work items

Important note: Field display names may be modified, but reference names of the custom work item and custom fields must remain unchanged for traceability and central reporting across projects/processes.

## Standard custom field for originating WITs: PRA needed
**Purpose of the custom fields in the origination work items: To mark the originating work item that a Risk Analysis is needed**

Display name: PRA Needed
Reference name: Custom.PRANeeded
Data type: Picklist(String)
Allowed values: "Yes", "No"

- This custom field is to be used consistently to indicate whether a Product Risk Analysis is required across all AzDo Projects/processes. All integrations, reports Analytics views, REST API calls, Power Automate flows and future automations will reference to the same standard custom field with the same reference name. Alternative fields must not be created.
- Field display names may be modified

## Standard New WIT: Risk
**Purpose of the new work item: To register the necessary information/data on the identified risk**

**System.WorkItemType = ‘Risk'**

The naming of the new work item is to standard and consistent across all AzDo Projects/Processes to enable tracking and central reporting. All integrations, reports, Analytics views, REST API calls, Power Automate flows and future automations will reference to the same standard name. Alternative names must not be created.

The workflow (System.State) of the this new work item type is to
be customized consistently with the following allowed values:

| Allowed values System.State field | Definition |
| --- | --- |
| New | Product Risk has been identified. |
| Active | Product Risk is being managed. |
| Closed | Product Risk is under control. |
| Removed | Product Risk is consciously accepted or no longer applicable. |

## Standard Custom & System fields for the new WIT: Risk

Purpose: To store/track data on the product Risk Analysis in a standard/consistent way in AzDo Projects/processes in Raboweb

### Specifications on custom and system fields in different groups in AzDo processes

#### Designated Group: Details

| Type of field | Display name | Reference name | Data type | Allowed values | Definition |
| --- | --- | --- | --- | --- | --- |
| System Field | Created Date | System.CreatedDate | Date/Time | N/A | The date and time when a work item was created. |
| System Field | Created By | System.CreatedBy | Identity | N/A | The name of the person who created the work item. |
| System Field | Closed Date | Microsoft.VSTS.Common.ClosedDate | Date/Time | N/A | The date and time when a work item was closed. |
| System Field | Closed By | Microsoft.VSTS.Common.ClosedBy | Identity | N/A | The name of the person who set the state to closed. |

#### Designated Group: Risk Classifications

| Type of field | Display name | Reference name | Data type | Allowed values | Definition |
| --- | --- | --- | --- | --- | --- |
| Custom Field | Risk Rating | Custom.RiskRating | Picklist | Low/Medium/High | To determine the agreed risk level (Low / Medium / High) together with the squad based on business impact and change of failure |
| Custom Field | Mitigate Reason | Custom.MitigatedReason | Text (Single Line) | N/A | Document the quality measures that reduce the risk. |

Important note: Field display names may be modified, but reference names of the custom work item and custom fields must remain unchanged for traceability and
central reporting across projects/processes.

## Monitoring/Reporting
**Purpose: To be able to monitor and report on the defined metrics for PRA data.**

To be able to deliver central regular reporting on PRA data, we need the same standardized technical foundation with consistent meta data across AzDo projects/processes in Raboweb. This means consistent
usage of custom fields (reference names of the fields, controlled list of same allowed values, the same workflow/states of the new custom work item type; Product Risk Analysis) across all AzDo projects/processes
in Raboweb. All integrations, reports, Analytics views, REST API calls, Power Automate flows and future automations must be built on the same/consistent meta-data foundation.

## Risk rating matrix

The matrix maps the impact on the business against the chance of failure.
Each numbered scenario corresponds to the risk rating and description below.

### Business impact (x axis) vs. Chance of failure (y axis)
**The below matrix shows the Risk Rating (RR) followed by the Risk level (RR 1 - Low Risk)**
| | Low chance (<25%) | Medium chance (25%-75%) | High chance (>75%) |
| --- | --- | --- | --- |
| Low impact | RR 1 — Low Risk | RR 2 — Low Risk | RR 3 - Medium Risk |
| Medium impact | RR 2 — Low Risk | RR 3 - Medium Risk | RR 4 — High Risk |
| High impact | RR 3 — Medium Risk | RR 4 - High Risk | RR 5 — Highest Risk |

## Quality attributes
Deliver value with the right quality at speed. That's what organizations ask of their IT-teams. To determine the right quality the teams use the quality attributes. These are a very useful tool to identify various characteristics of quality that are important for the stakeholders of an IT-system.

Functional testing usually takes up most of the effort and time spent on testing. Often however, the non-functional testing gets less attention than it should, because many IT-failures relate to non-functional problems. The Attributes are derived from the ISO/IEC 25010:2023 standard and used as a basis within the Rabobank Test Vision. They are the basis for the Product Risk analysis as well. Below the detail descriptions can be found

**Availability**
The degree to which the software is operational and accessible when required for use.
*Ensures that the system is reliable and available to users whenever needed, minimizing downtime.*

**Operability**
The degree to which the software can be operated and controlled by its users.
*Ensures that the system is easy to manage and operate, facilitating smooth day-to-day operations.*

**Security**
The degree to which the software protects against unauthorized access and vulnerabilities.
*Ensures that the system is protected from security threats, safeguarding sensitive data and maintaining user trust.*

**Functionality**
The degree to which the software provides all required features and delivers results accurately.
*Ensures that the software includes necessary capabilities and consistently produces the expected results.*

**Performance**
The speed and efficiency with which the software performs its functions under specified conditions.
*Ensures that the software operates quickly and efficiently, providing a good user experience.*

**Sustainability**
The degree to which the software can be maintained and evolved over its lifecycle with minimal environmental impact.
*Ensures that the software development and operation practices are environmentally friendly and sustainable.*

**Maintainability**
The ease with which the software can be modified to correct defects, improve performance, or adapt to a changed environment.
*Ensures that the software can be easily updated and maintained over time, reducing long-term costs and effort.*

**Resilience**
The ability of the software to recover from failures and continue to operate.
*Ensures that the system can handle and recover from unexpected issues without significant impact on users.*

**Usability**
The ease with which users can learn, use, and interact with the software.
*Ensures that the software is user-friendly and accessible to all users, including those with disabilities.*


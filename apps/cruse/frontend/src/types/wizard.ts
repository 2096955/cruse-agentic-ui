import type { RJSFSchema, UiSchema } from '@rjsf/utils';

export interface WizardStep {
  stepIndex: number;
  title: string;
  description?: string;
  schema: RJSFSchema;
  uiSchema?: UiSchema;
  icon?: string;
}

export interface WizardDefinition {
  wizard: true;
  title: string;
  description?: string;
  steps: WizardStep[];
  color?: string;
  icon?: string;
}

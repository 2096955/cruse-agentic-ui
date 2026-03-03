'use client';

import { useCallback, useState } from 'react';
import {
  Box,
  Button,
  Step,
  StepLabel,
  Stepper,
  Typography,
} from '@mui/material';
import {
  ArrowBack as BackIcon,
  ArrowForward as NextIcon,
  Send as SubmitIcon,
} from '@mui/icons-material';
import { motion, AnimatePresence } from 'framer-motion';
import type { WizardDefinition } from '@/types/wizard';
import { SchemaForm } from '@/components/widget/SchemaForm';
import { useWebSocket } from '@/hooks/useWebSocket';
import { useCruseStore } from '@/store/cruseStore';

interface WizardWidgetProps {
  definition: WizardDefinition;
}

export function WizardWidget({ definition }: WizardWidgetProps) {
  const { steps, title } = definition;

  if (!steps || steps.length === 0) {
    return <Typography color="text.secondary">No wizard steps configured.</Typography>;
  }

  const [activeStep, setActiveStep] = useState(0);
  const [stepData, setStepData] = useState<Record<number, Record<string, unknown>>>({});
  const { sendMessage } = useWebSocket();
  const setWidgetSubmitted = useCruseStore((s) => s.setWidgetSubmitted);

  const currentStep = steps[activeStep];
  const isFirstStep = activeStep === 0;
  const isLastStep = activeStep === steps.length - 1;

  const handleStepFormChange = useCallback(
    (formData: Record<string, unknown>) => {
      setStepData((prev) => ({
        ...prev,
        [currentStep.stepIndex]: formData,
      }));
    },
    [currentStep.stepIndex],
  );

  const handleBack = useCallback(() => {
    setActiveStep((prev) => Math.max(0, prev - 1));
  }, []);

  const handleNext = useCallback(() => {
    setActiveStep((prev) => Math.min(steps.length - 1, prev + 1));
  }, [steps.length]);

  const handleSubmit = useCallback(() => {
    // Merge all step data into a single payload keyed by step title
    const allData: Record<string, unknown> = {};
    for (const step of steps) {
      const data = stepData[step.stepIndex] || {};
      allData[step.title] = data;
    }
    sendMessage('<wizard submitted>', allData);
    setWidgetSubmitted(true);
  }, [steps, stepData, sendMessage, setWidgetSubmitted]);

  return (
    <Box sx={{ width: '100%' }}>
      {/* Stepper header */}
      <Stepper
        activeStep={activeStep}
        alternativeLabel
        sx={{ mb: 2, pt: 1 }}
      >
        {steps.map((step) => (
          <Step key={step.stepIndex}>
            <StepLabel>{step.title}</StepLabel>
          </Step>
        ))}
      </Stepper>

      {/* Step description */}
      {currentStep.description && (
        <Typography
          variant="body2"
          color="text.secondary"
          sx={{ mb: 1.5, px: 0.5 }}
        >
          {currentStep.description}
        </Typography>
      )}

      {/* Animated step content */}
      <AnimatePresence mode="wait">
        <motion.div
          key={activeStep}
          initial={{ opacity: 0, x: 30 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -30 }}
          transition={{ duration: 0.2 }}
        >
          <SchemaForm
            schema={currentStep.schema}
            formData={stepData[currentStep.stepIndex] || {}}
            onChange={handleStepFormChange}
          />
        </motion.div>
      </AnimatePresence>

      {/* Navigation buttons */}
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          mt: 2,
          gap: 1,
        }}
      >
        <Button
          variant="outlined"
          startIcon={<BackIcon />}
          onClick={handleBack}
          disabled={isFirstStep}
          size="small"
        >
          Back
        </Button>

        {isLastStep ? (
          <Button
            variant="contained"
            endIcon={<SubmitIcon />}
            onClick={handleSubmit}
            size="small"
          >
            Submit
          </Button>
        ) : (
          <Button
            variant="contained"
            endIcon={<NextIcon />}
            onClick={handleNext}
            size="small"
          >
            Next
          </Button>
        )}
      </Box>

      {/* Step counter */}
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ mt: 1, display: 'block', textAlign: 'center' }}
      >
        Step {activeStep + 1} of {steps.length} &mdash; {title}
      </Typography>
    </Box>
  );
}

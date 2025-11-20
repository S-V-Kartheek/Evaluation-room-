import axios from 'axios';

const API_BASE_URL = 'http://localhost:8000';

export interface CaseData {
  case_type: string;
  facts: string;
  charges: string;
  evidence?: string;
}

export interface CaseResponse {
  id: number;
  case_type: string;
  facts: string;
  charges: string;
  evidence?: string;
  session_id: string;
}

export interface HelpRequest {
  session_id: string;
  help_type: 'understand' | 'custom';
  custom_query?: string;
}

export interface AnalysisResponse {
  win_probability: number;
  case_cons: string[];
}

export const api = {
  createCase: async (caseData: CaseData): Promise<CaseResponse> => {
    const response = await axios.post(`${API_BASE_URL}/api/case/create`, caseData);
    return response.data;
  },

  getHelp: async (helpRequest: HelpRequest): Promise<{ content: string }> => {
    const response = await axios.post(`${API_BASE_URL}/api/help`, helpRequest);
    return response.data;
  },

  analyzeCase: async (sessionId: string): Promise<AnalysisResponse> => {
    const response = await axios.post(`${API_BASE_URL}/api/analyze/${sessionId}`);
    return response.data;
  },

  getWebSocketUrl: (sessionId: string): string => {
    return `ws://localhost:8000/ws/simulation/${sessionId}`;
  }
};

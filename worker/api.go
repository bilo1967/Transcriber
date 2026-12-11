package main

import (
	"bytes"
 "context"
	"fmt"
	"io"
	"log"
	"mime/multipart"
	"net/http"
	"os"
	"path/filepath"
	"time"
	"encoding/json"
)

func fetchTask() (*Task, error) {

	client := &http.Client{
		Timeout: 10 * time.Second,
	}

	req, _ := http.NewRequest("GET", config.API.DequeueURL, nil)
	req.Header.Set("X-API-Key", config.API.APIKey)

	resp, err := client.Do(req)

	if err != nil {
		return nil, err
	}

	defer resp.Body.Close()

	if resp.StatusCode == http.StatusNoContent {
		return nil, nil
	}

	if resp.StatusCode != http.StatusOK {

		body, _ := io.ReadAll(resp.Body)

		return nil, fmt.Errorf(
			"unexpected status: %d, body: %s",
			resp.StatusCode,
			string(body),
		)
	}

	var task Task

	if err := json.NewDecoder(resp.Body).Decode(&task); err != nil {
		return nil, err
	}

	return &task, nil
}

func downloadInput(ctx context.Context, url, destPath, apiKey string, timeoutSec int, maxBytes int64) error {

	client := &http.Client{
		Timeout: time.Duration(timeoutSec) * time.Second,
	}

	req, err := http.NewRequestWithContext(ctx, "GET", url, nil)
	if err != nil {
		return err
	}

	req.Header.Set("X-API-Key", apiKey)

	resp, err := client.Do(req)
	if err != nil {
		return err
	}

	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("HTTP %d", resp.StatusCode)
	}

	out, err := os.Create(destPath)
	if err != nil {
		return err
	}

	defer out.Close()

	if resp.ContentLength > maxBytes { return fmt.Errorf("input archive too large") }
 n, err := io.Copy(out, io.LimitReader(resp.Body, maxBytes+1))
 if n > maxBytes { return fmt.Errorf("input archive too large") }
 return err
}

func sendErrorResult(task *Task, start time.Time, errMsg string) {
	sendResult(Result{
		TaskID:         task.TaskID,
		TaskType:       task.TaskType,
		Status:         "failed",
		ProcessingTime: time.Since(start).Seconds(),
		Error:          errMsg,
	}, "")
}

func sendResult(res Result, filePath string) {
	var body bytes.Buffer
	writer := multipart.NewWriter(&body)

	writer.WriteField("task_id", res.TaskID)
	writer.WriteField("task_type", res.TaskType)
	writer.WriteField("status", res.Status)
	writer.WriteField("processing_time", fmt.Sprintf("%.3f", res.ProcessingTime))
	if res.Error != "" {
		writer.WriteField("error", res.Error)
	}
	if res.ResultFileExt != "" {
		writer.WriteField("result_file_ext", res.ResultFileExt)
	}

	if filePath != "" && res.Status == "completed" {
		file, err := os.Open(filePath)
		if err != nil {
			log.Printf("Cannot open result file: %v", err)
			return
		}
		defer file.Close()

		part, err := writer.CreateFormFile("result_file", filepath.Base(filePath))
		if err != nil {
			log.Printf("Cannot create form file: %v", err)
			return
		}
		if _, err := io.Copy(part, file); err != nil {
			log.Printf("Cannot copy file data: %v", err)
			return
		}
	}

	writer.Close()

	req, err := http.NewRequest("POST", config.API.WebhookURL, &body)
	if err != nil {
		log.Printf("Cannot create request: %v", err)
		return
	}
	req.Header.Set("X-API-Key", config.API.APIKey)
	req.Header.Set("Content-Type", writer.FormDataContentType())

	client := &http.Client{
		Timeout: 30 * time.Second,
		Transport: &http.Transport{
			DisableKeepAlives: true,
		},
	}

	resp, err := client.Do(req)
	if err != nil {
		log.Printf("Webhook error: %v", err)
		return
	}
	defer resp.Body.Close()

	if resp.StatusCode == 200 {
		log.Printf("Result for task %s sent successfully", res.TaskID)
	} else {
		bodyResp, _ := io.ReadAll(resp.Body)
		log.Printf("Webhook returned %d: %s", resp.StatusCode, string(bodyResp))
	}
}

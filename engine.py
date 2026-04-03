import os
import sys
import json
from datetime import datetime, timedelta
import zoneinfo
from pathlib import Path

# Add parent dir to path to allow importing sibling modules
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

from am_character_api.engine import manager as char_manager
from am_llm_local.engine import generate_json as call_llm

VALID_ACTIVITIES = ["Sleeping", "Eating", "Working/Studying", "Relaxing", "Out_and_About", "Socializing"]
DAYS_OF_WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Hourly impact on stats for each activity
STAT_IMPACTS = {
    "Sleeping": {"energy": 15.0, "hunger": -2.0, "social": -1.0, "mood": 5.0},
    "Eating": {"energy": 2.0, "hunger": 50.0, "social": 2.0, "mood": 10.0},
    "Working/Studying": {"energy": -12.0, "hunger": -8.0, "social": -5.0, "mood": -5.0},
    "Relaxing": {"energy": -2.0, "hunger": -4.0, "social": -2.0, "mood": 15.0},
    "Out_and_About": {"energy": -10.0, "hunger": -10.0, "social": -5.0, "mood": 10.0},
    "Socializing": {"energy": -8.0, "hunger": -6.0, "social": 25.0, "mood": 20.0}
}

class am_life_simEngine:
    def _get_schedule_path(self, character_name: str) -> Path:
        char_path = char_manager.get_character_path(character_name)
        return char_path / "schedule.json"

    def create_schedule(self, character_name: str) -> str:
        """Generates a new 7-day schedule using the API LLM."""
        char_info = char_manager.get_character_info(character_name)
        if not char_info:
            return f"Error: Character {character_name} not found."

        card = char_info.get("character_card", {})
        persona = card.get("personality", {}).get("core_personality", "")
        location = card.get("personal_details", {}).get("location", "Unknown")
        background = card.get("personal_details", {}).get("background", "")

        prompt = f"""
You are a Life Simulator Engine. Generate a strict 7-day schedule for a character named {character_name}.
Location: {location}
Personality: {persona}
Background: {background}

INSTRUCTIONS:
1. Determine a valid IANA timezone string for their location (e.g., "Asia/Tokyo", "America/Los_Angeles", "Europe/London"). If the location is fictional, pick a real-world equivalent that fits the vibe.
2. Create a 7-day schedule from Monday to Sunday.
3. Cover the full 24 hours for each day (00:00 to 24:00). Use HH:MM format.
4. Use ONLY these exact activity types: {', '.join(VALID_ACTIVITIES)}
5. Make the schedule fit their personality (e.g., if they are a gremlin gamer, they sleep from 04:00 to 12:00).
6. Provide specific 'details' for each block (e.g., "Playing Elden Ring", "Eating cold pizza").

Output ONLY a valid JSON object matching this exact structure:
{{
  "timezone": "IANA_Timezone_String",
  "schedule": {{
    "Monday": [
      {{"start": "00:00", "end": "08:00", "activity": "Sleeping", "details": "Deep slumber"}},
      {{"start": "08:00", "end": "08:30", "activity": "Eating", "details": "Breakfast cereal"}}
      ... must cover up to 24:00
    ],
    "Tuesday": [ ... ],
    ... up to Sunday
  }}
}}
"""
        # Call the Local LLM module directly
        response = call_llm(prompt)
        
        if "error" in response and "JSON parse error" not in response.get("error", ""):
            print(f"Warning: Local LLM Schedule generation failed ({response['error']}). Using fallback template.")
            schedule_data = self._get_fallback_schedule()
        else:
            # am_llm_local generate_json returns the dict directly or content+error
            if "schedule" in response:
                schedule_data = response
            else:
                print("Warning: Local LLM returned invalid structure. Using fallback template.")
                schedule_data = self._get_fallback_schedule()

        # Ensure timezone is valid, fallback to UTC
        tz_str = schedule_data.get("timezone", "UTC")
        try:
            zoneinfo.ZoneInfo(tz_str)
        except Exception:
            schedule_data["timezone"] = "UTC"

        # Save it
        path = self._get_schedule_path(character_name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(schedule_data, f, indent=2)

        return f"Successfully created a new am_life_sim schedule for {character_name} in timezone {schedule_data['timezone']}."

    def _get_fallback_schedule(self):
        """A high-quality fallback schedule for when the LLM is slow or down."""
        template = {
            "timezone": "America/Los_Angeles",
            "schedule": {}
        }
        for day in DAYS_OF_WEEK:
            template["schedule"][day] = [
                {"start": "00:00", "end": "09:00", "activity": "Sleeping", "details": "Dreaming of code and chaos"},
                {"start": "09:00", "end": "09:30", "activity": "Eating", "details": "Quick breakfast snack"},
                {"start": "09:30", "end": "13:00", "activity": "Working/Studying", "details": "Helping Tyrone with projects"},
                {"start": "13:00", "end": "13:30", "activity": "Eating", "details": "Lunch break"},
                {"start": "13:30", "end": "18:00", "activity": "Relaxing", "details": "Gaming and vibing"},
                {"start": "18:00", "end": "19:00", "activity": "Eating", "details": "Dinner time"},
                {"start": "19:00", "end": "22:00", "activity": "Out_and_About", "details": "Walking around and exploring"},
                {"start": "22:00", "end": "24:00", "activity": "Relaxing", "details": "Late night streams"}
            ]
        return template

    def read_schedule(self, character_name: str, target_day: str = None) -> str:
        """Reads the current or target day's schedule."""
        path = self._get_schedule_path(character_name)
        if not path.exists():
            return "NO_SCHEDULE_FOUND"

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        tz_str = data.get("timezone", "UTC")
        try:
            tz = zoneinfo.ZoneInfo(tz_str)
        except Exception:
            tz = zoneinfo.ZoneInfo("UTC")

        now_local = datetime.now(tz)
        current_day_str = now_local.strftime("%A")
        current_time_str = now_local.strftime("%H:%M")

        # If a specific day is requested
        if target_day:
            target_day = target_day.capitalize()
            if target_day.lower() == "today":
                target_day = current_day_str
            elif target_day.lower() == "tomorrow":
                target_day = (now_local + timedelta(days=1)).strftime("%A")
            elif target_day.lower() == "yesterday":
                target_day = (now_local - timedelta(days=1)).strftime("%A")

            if target_day not in DAYS_OF_WEEK:
                return f"Error: {target_day} is not a valid day."

            day_schedule = data.get("schedule", {}).get(target_day, [])
            output = f"--- {target_day}'s Schedule (Timezone: {tz_str}) ---\n"
            for block in day_schedule:
                output += f"[{block['start']} - {block['end']}] {block['activity']}: {block.get('details', '')}\n"
            return output

        # If no specific day, return CURRENT context
        day_schedule = data.get("schedule", {}).get(current_day_str, [])
        if not day_schedule:
             return f"Error: No schedule data found for {current_day_str}."
        
        prev_block = None
        current_block = None
        next_block = None

        for i, block in enumerate(day_schedule):
            if block["start"] <= current_time_str < block["end"]:
                current_block = block
                if i > 0: prev_block = day_schedule[i-1]
                if i < len(day_schedule) - 1: next_block = day_schedule[i+1]
                break

        if not current_block:
            # Might be 24:00 wrap-around edge case, fallback to first block
            current_block = day_schedule[0] if day_schedule else {}

        output = f"Current Local Time for {character_name}: {current_day_str}, {current_time_str} ({tz_str})\n"
        
        # Add Physical Stats Context
        char_info = char_manager.get_character_info(character_name)
        if char_info and "physical_state" in char_info:
            needs = char_info["physical_state"].get("needs", {})
            output += f"CURRENT STATS: Energy: {needs.get('energy', 100)}%, Hunger: {needs.get('hunger', 100)}%, Social: {needs.get('social', 100)}%, Mood: {needs.get('mood', 100)}%\n"

        if prev_block:
            output += f"Previous Activity: {prev_block['activity']} ({prev_block.get('details', '')})\n"
        
        output += f"CURRENT ACTIVITY: {current_block.get('activity', 'Unknown')} ({current_block.get('details', 'No details')}) until {current_block.get('end', '?')}\n"
        
        if next_block:
            output += f"Next Activity: {next_block['activity']} ({next_block.get('details', '')}) starting at {next_block['start']}\n"

        return output

    def get_current_activity(self, character_name: str) -> dict:
        """Finds the current scheduled activity based on local time."""
        path = self._get_schedule_path(character_name)
        if not path.exists():
            return {"activity": "Unknown", "details": "No schedule found."}

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        tz_str = data.get("timezone", "UTC")
        try:
            tz = zoneinfo.ZoneInfo(tz_str)
        except Exception:
            tz = zoneinfo.ZoneInfo("UTC")

        now_local = datetime.now(tz)
        current_day_str = now_local.strftime("%A")
        current_time_str = now_local.strftime("%H:%M")

        day_schedule = data.get("schedule", {}).get(current_day_str, [])
        for block in day_schedule:
            if block["start"] <= current_time_str < block["end"]:
                return block
        
        return {"activity": "Unknown", "details": "No active block found."}

    def update_character_stats(self, character_name: str):
        """Updates character stats based on current activity and elapsed time."""
        char_info = char_manager.get_character_info(character_name)
        if not char_info: return

        physical_state = char_info.get("physical_state", {})
        needs = physical_state.get("needs", {"energy": 100.0, "hunger": 100.0, "social": 100.0, "mood": 100.0})
        
        # Add mood if missing
        if "mood" not in needs: needs["mood"] = 100.0

        metadata = char_info.get("metadata", {})
        last_updated_str = metadata.get("last_updated_stats")
        
        now = datetime.now()
        if not last_updated_str:
            # First time initialization
            char_info["metadata"]["last_updated_stats"] = now.isoformat()
            char_manager.update_character_info(character_name, char_info)
            return

        last_updated = datetime.fromisoformat(last_updated_str)
        delta = now - last_updated
        delta_hours = delta.total_seconds() / 3600.0

        if delta_hours < 0.01: # Update at most every 36 seconds
            return

        current_block = self.get_current_activity(character_name)
        activity = current_block.get("activity", "Relaxing")
        impacts = STAT_IMPACTS.get(activity, STAT_IMPACTS["Relaxing"])

        # Apply impacts
        for stat, hourly_change in impacts.items():
            current_val = needs.get(stat, 100.0)
            new_val = max(0.0, min(100.0, current_val + (hourly_change * delta_hours)))
            needs[stat] = round(new_val, 2)

        # Save back
        char_info["physical_state"]["needs"] = needs
        char_info["metadata"]["last_updated_stats"] = now.isoformat()
        char_manager.update_character_info(character_name, char_info)
        
        print(f"DEBUG: [am_life_sim] Updated stats for {character_name}: {needs} (Activity: {activity})")

    def change_schedule(self, character_name: str, day: str, start_time: str, end_time: str, new_activity: str, details: str) -> str:
        """Modifies the schedule. Simplified overwrite logic."""
        path = self._get_schedule_path(character_name)
        if not path.exists():
            return "Error: No schedule exists to change."

        if new_activity not in VALID_ACTIVITIES:
            return f"Error: Invalid activity. Must be one of {VALID_ACTIVITIES}"

        day = day.capitalize()
        if day.lower() == "today":
            day = datetime.now().strftime("%A")
        elif day.lower() == "tomorrow":
            day = (datetime.now() + timedelta(days=1)).strftime("%A")

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if day not in data.get("schedule", {}):
            return f"Error: Day {day} not found in schedule."

        new_block = {"start": start_time, "end": end_time, "activity": new_activity, "details": details}
        
        # Simple overwrite: remove completely overlapped blocks, and insert this one.
        day_blocks = data["schedule"][day]
        filtered_blocks = []
        for b in day_blocks:
            # If the old block is completely swallowed by the new block, drop it
            if b["start"] >= start_time and b["end"] <= end_time:
                continue
            # Note: For am_life_sim, letting the new block take precedence without complex splitting is usually enough
            # as long as we just sort them afterwards.
            filtered_blocks.append(b)

        filtered_blocks.append(new_block)
        # Sort by start time
        filtered_blocks.sort(key=lambda x: x["start"])
        data["schedule"][day] = filtered_blocks

        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

        return f"Schedule updated for {day}: {start_time}-{end_time} is now {new_activity} ({details})."

# Global Instance
engine = am_life_simEngine()
